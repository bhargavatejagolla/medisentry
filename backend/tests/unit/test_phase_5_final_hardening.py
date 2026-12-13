from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.dependencies import get_current_user
from app.auth.schemas import AuthenticatedUser
import app.clinical.engine.orchestrator as orch_mod
from app.clinical.engine import run_clinical_orchestration
from app.db.base import Base
from app.db.models.identity import (
    OrganizationMembershipRow,
    OrganizationRow,
    PatientAccessRow,
    PermissionRow,
    ProfileRow,
    RolePermissionRow,
    RoleRow,
)
from app.db.models.medication import PatientMedicationRow
from app.db.models.patient import PatientAllergyRow, PatientRow
from app.db.models.safety import ClinicalEvidenceRow
from app.db.session import get_db
from app.main import app
from app.services.assessment_service import get_assessment, run_and_persist_assessment


def _mem_session_factory() -> sessionmaker[Session]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)


def test_review_transitions_write_access_concurrency_and_cross_patient_compare() -> None:
    factory = _mem_session_factory()
    db = factory()
    try:
        org = OrganizationRow(slug="clinic-hard", name="Clinic Hard")
        writer = ProfileRow(display_name="Dr. Write", status="active")
        reader = ProfileRow(display_name="Dr. ReadOnly", status="active")
        role = RoleRow(name="clinician", description="Clinician")
        perms = [
            PermissionRow(code="patient.read", description="Read"),
            PermissionRow(code="assessment.read", description="Read assessment"),
            PermissionRow(code="alert.read", description="Read alerts"),
            PermissionRow(code="alert.review", description="Review alerts"),
        ]
        db.add_all([org, writer, reader, role, *perms])
        db.flush()
        for p in perms:
            db.add(RolePermissionRow(role_id=role.id, permission_id=p.id))
        db.add_all(
            [
                OrganizationMembershipRow(organization_id=org.id, user_id=writer.id, role_id=role.id, status="active"),
                OrganizationMembershipRow(organization_id=org.id, user_id=reader.id, role_id=role.id, status="active"),
            ]
        )

        p1 = PatientRow(organization_id=org.id, display_name="Patient 1", age=70, egfr=22.0, pregnancy_status="not_pregnant", allergy_status="no_known_allergies")
        p2 = PatientRow(organization_id=org.id, display_name="Patient 2", age=72, egfr=25.0, pregnancy_status="not_pregnant", allergy_status="no_known_allergies")
        db.add_all([p1, p2])
        db.flush()

        db.add_all(
            [
                PatientAccessRow(organization_id=org.id, patient_id=p1.id, user_id=writer.id, access_level="write"),
                PatientAccessRow(organization_id=org.id, patient_id=p2.id, user_id=writer.id, access_level="write"),
                PatientAccessRow(organization_id=org.id, patient_id=p1.id, user_id=reader.id, access_level="read"),
                PatientMedicationRow(patient_id=p1.id, original_name="Metformin 500mg", normalized_name="metformin", status="active"),
                PatientMedicationRow(patient_id=p2.id, original_name="Metformin 500mg", normalized_name="metformin", status="active"),
            ]
        )
        db.commit()

        a1 = run_and_persist_assessment(db, str(p1.id))
        a2 = run_and_persist_assessment(db, str(p2.id))
        assert a1 is not None and a2 is not None
        alert_id = a1["alerts"][0]["id"]

        def override_db():
            s = factory()
            try:
                yield s
            finally:
                s.close()

        active_user = {"id": str(writer.id), "email": "w@example.com"}

        def override_user():
            return AuthenticatedUser(id=active_user["id"], email=active_user["email"], role="authenticated")

        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[get_current_user] = override_user

        client = TestClient(app)
        headers = {"X-Organization-Id": str(org.id)}

        # Cross-patient comparison must be rejected (422)
        cmp_res = client.get(f"/assessments/compare?baseline_id={a1['id']}&current_id={a2['id']}", headers=headers)
        assert cmp_res.status_code == 422

        # Read-only user cannot review alert (404 due to write-access filter)
        active_user["id"] = str(reader.id)
        ro_res = client.post(f"/alerts/{alert_id}/review", headers=headers, json={"action": "acknowledge"})
        assert ro_res.status_code == 404

        # Writer reviews with optimistic concurrency & structured note/reason
        active_user["id"] = str(writer.id)
        r1 = client.post(
            f"/alerts/{alert_id}/review",
            headers=headers,
            json={"action": "resolve", "reason": "Held metformin", "note": "Discussed with patient", "expected_version": 1},
        )
        assert r1.status_code == 200
        assert r1.json()["version"] == 2

        # Stale expected_version -> 409 Conflict
        stale_res = client.post(
            f"/alerts/{alert_id}/review",
            headers=headers,
            json={"action": "reopen", "expected_version": 1},
        )
        assert stale_res.status_code == 409

        # Invalid transition: cannot dismiss a resolved alert without reopening -> 422
        inv_res = client.post(
            f"/alerts/{alert_id}/review",
            headers=headers,
            json={"action": "dismiss", "reason": "Duplicate"},
        )
        assert inv_res.status_code == 422

        # Structured history preserves separate previous_status, new_status, reason, note, reviewer_role
        hist_res = client.get(f"/alerts/{alert_id}/reviews", headers=headers)
        assert hist_res.status_code == 200
        item = hist_res.json()[0]
        assert item["previous_status"] == "open"
        assert item["new_status"] == "resolved"
        assert item["reason"] == "Held metformin"
        assert item["note"] == "Discussed with patient"
        assert item["reviewer_role"] == "clinician"
    finally:
        app.dependency_overrides.clear()
        db.close()


def test_snapshot_immutability_evidence_distinction_and_partial_failure_traces(monkeypatch) -> None:
    db = _mem_session_factory()()
    try:
        org = OrganizationRow(slug="clinic-snap", name="Clinic Snap")
        db.add(org)
        db.flush()
        patient = PatientRow(organization_id=org.id, display_name="Snap Patient", age=68, weight_kg=64.0, egfr=28.0, pregnancy_status="not_pregnant", allergy_status="known_allergies")
        db.add(patient)
        db.flush()
        db.add(PatientAllergyRow(organization_id=org.id, patient_id=patient.id, substance="penicillin", severity="severe", clinical_status="active", verification_status="confirmed"))
        db.add(PatientMedicationRow(patient_id=patient.id, original_name="Metformin 500mg", normalized_name="metformin", status="active"))
        db.commit()

        # Run initial assessment -> 1 med so interactions/duplicates traces are "skipped"
        orch_ok = run_clinical_orchestration(db, patient)
        outcomes = {t.domain: t.outcome for t in orch_ok.traces}
        assert outcomes["interaction"] == "skipped"
        assert outcomes["duplicate"] == "skipped"

        persisted = run_and_persist_assessment(db, str(patient.id))
        assert persisted is not None
        assert persisted["summary"]["assessment_completeness"] == "complete"
        assert persisted["clinical_context"]["allergies"][0]["substance"] == "penicillin"

        # Engine-generated explanation must NOT be labelled governed_clinical_evidence
        ev_types = {
            ev.evidence_type
            for ev in db.scalars(select(ClinicalEvidenceRow).where(ClinicalEvidenceRow.assessment_id == persisted["id"])).all()
        }
        assert "engine_generated_explanation" in ev_types

        # Mutate live patient eGFR -> historical assessment snapshot must remain immutable!
        patient.egfr = 90.0
        db.commit()
        reloaded = get_assessment(db, persisted["id"])
        assert reloaded is not None
        assert reloaded["clinical_context"]["demographics"]["egfr"] == 28.0

        # Simulate partial evaluator failure -> assessment must be marked partial_incomplete
        def _boom(*_args, **_kwargs):
            raise RuntimeError("simulated renal failure")

        monkeypatch.setattr(orch_mod, "evaluate_renal_dose_safety", _boom)
        partial = run_and_persist_assessment(db, str(patient.id))
        assert partial is not None
        assert partial["summary"]["assessment_completeness"] == "partial_incomplete"
        assert "incomplete" in partial["no_issue_statement"].lower()
    finally:
        db.close()
