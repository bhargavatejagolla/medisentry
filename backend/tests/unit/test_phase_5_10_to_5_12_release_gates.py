from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.dependencies import get_current_user
from app.auth.schemas import AuthenticatedUser
from app.clinical.context import build_clinical_patient_context
from app.clinical.contraindications import evaluate_patient_contraindications
from app.clinical.contracts import ExpandedMedication
from app.db.base import Base
from app.db.models.audit import AuditEventRow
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
from app.db.session import get_db
from app.main import app
from app.services.assessment_service import run_and_persist_assessment


def _mem_session_factory() -> sessionmaker[Session]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)


def test_5a_aspirin_nsaid_is_cross_reactivity_caution_only() -> None:
    db = _mem_session_factory()()
    try:
        org = OrganizationRow(slug="clinic-5a", name="Clinic 5A")
        db.add(org)
        db.flush()
        p = PatientRow(organization_id=org.id, display_name="ASA Allergy", age=45, allergy_status="known_allergies", pregnancy_status="not_pregnant")
        db.add(p)
        db.flush()
        db.add(PatientAllergyRow(organization_id=org.id, patient_id=p.id, substance="aspirin", severity="moderate", clinical_status="active", verification_status="confirmed"))
        db.flush()
        ctx = build_clinical_patient_context(db, p)
        findings = evaluate_patient_contraindications(
            ctx,
            [ExpandedMedication(0, "m1", "Ibuprofen 400mg", "active", None, None, ("ibuprofen",), 0.98, False, False, "exact")],
        )
        assert len(findings) == 1
        assert findings[0].rule_code == "ALLERGY-CROSS-REACTIVITY"
        assert findings[0].uncertainty is True
    finally:
        db.close()


def test_510_511_review_lifecycle_findings_evidence_and_comparison() -> None:
    factory = _mem_session_factory()
    db = factory()
    try:
        org = OrganizationRow(slug="clinic-511", name="Clinic 511")
        user = ProfileRow(display_name="Dr. 511", status="active")
        role = RoleRow(name="clinician", description="Clinician")
        perms = [
            PermissionRow(code="patient.read", description="Read"),
            PermissionRow(code="assessment.read", description="Read assessment"),
            PermissionRow(code="assessment.run", description="Run assessment"),
            PermissionRow(code="alert.read", description="Read alerts"),
            PermissionRow(code="alert.review", description="Review alerts"),
        ]
        db.add_all([org, user, role, *perms])
        db.flush()
        for p in perms:
            db.add(RolePermissionRow(role_id=role.id, permission_id=p.id))
        db.add(OrganizationMembershipRow(organization_id=org.id, user_id=user.id, role_id=role.id, status="active"))

        patient = PatientRow(organization_id=org.id, display_name="Compare Patient", age=70, egfr=24.0, pregnancy_status="not_pregnant", allergy_status="no_known_allergies")
        db.add(patient)
        db.flush()
        db.add(PatientAccessRow(organization_id=org.id, patient_id=patient.id, user_id=user.id, access_level="write"))
        db.add(PatientMedicationRow(patient_id=patient.id, original_name="Metformin 500mg", normalized_name="metformin", status="active"))
        db.commit()

        # Baseline assessment (1 med: Metformin -> renal LT30)
        base = run_and_persist_assessment(db, str(patient.id))
        assert base is not None

        # Add Amitriptyline (age>=65 Beers) and run second assessment
        db.add(PatientMedicationRow(patient_id=patient.id, original_name="Amitriptyline 25mg", normalized_name="amitriptyline", status="active"))
        db.commit()
        curr = run_and_persist_assessment(db, str(patient.id))
        assert curr is not None

        def override_db():
            s = factory()
            try:
                yield s
            finally:
                s.close()

        def override_user():
            return AuthenticatedUser(id=str(user.id), email="511@example.com", role="authenticated")

        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[get_current_user] = override_user

        client = TestClient(app)
        headers = {"X-Organization-Id": str(org.id)}

        # 5.11 endpoints
        f_res = client.get(f"/assessments/{curr['id']}/findings", headers=headers)
        assert f_res.status_code == 200
        assert len(f_res.json()) >= 2

        ev_res = client.get(f"/assessments/{curr['id']}/evidence", headers=headers)
        assert ev_res.status_code == 200
        assert len(ev_res.json()) >= 2

        cmp_res = client.get(f"/assessments/compare?baseline_id={base['id']}&current_id={curr['id']}", headers=headers)
        assert cmp_res.status_code == 200
        cmp_body = cmp_res.json()
        assert "amitriptyline 25mg" in cmp_body["medications_added"]
        assert any(a["rule_id"] == "AGE-GER-BEERS-TCA" for a in cmp_body["new_findings"])
        assert any(a["rule_id"] == "RENAL-METFORMIN-LT30" for a in cmp_body["persistent_findings"])

        # 5.10 full review lifecycle: acknowledge -> resolve -> reopen -> dismiss (with reason & note)
        target_alert_id = f_res.json()[0]["id"]
        assert client.post(f"/alerts/{target_alert_id}/review", headers=headers, json={"action": "acknowledge"}).status_code == 200
        assert client.post(f"/alerts/{target_alert_id}/review", headers=headers, json={"action": "resolve", "note": "Dose adjusted"}).status_code == 200
        reopen_res = client.post(f"/alerts/{target_alert_id}/review", headers=headers, json={"action": "reopen", "reason": "New lab"}).json()
        assert reopen_res["previous_status"] == "resolved"
        assert reopen_res["review_status"] == "open"

        # Dismiss without reason must fail 422
        assert client.post(f"/alerts/{target_alert_id}/review", headers=headers, json={"action": "dismiss"}).status_code == 422
        assert client.post(f"/alerts/{target_alert_id}/review", headers=headers, json={"action": "dismiss", "reason": "Patient stopped med", "note": "Confirmed"}).status_code == 200

        hist_res = client.get(f"/alerts/{target_alert_id}/reviews", headers=headers)
        assert hist_res.status_code == 200
        decisions = [h["decision"] for h in hist_res.json()]
        assert decisions == ["acknowledge", "resolve", "reopen", "dismiss"]

        audits = list(db.scalars(select(AuditEventRow).where(AuditEventRow.target_id == target_alert_id)).all())
        assert len(audits) == 4
    finally:
        app.dependency_overrides.clear()
        db.close()
