from __future__ import annotations

import json
from datetime import UTC, datetime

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
from app.db.models.patient import (
    ClinicalObservationRow,
    PatientAllergyRow,
    PatientConditionRow,
    PatientRow,
)
from app.clinical.evidence import seed_default_clinical_evidence_and_interactions
from app.db.models.safety import (
    AlertRow,
    AssessmentMedicationSnapshotRow,
    AssessmentRow,
    ClinicalEvidenceRow,
)
from app.db.session import get_db
from app.main import app
from app.services.assessment_service import compare_assessments, get_assessment, run_and_persist_assessment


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
            PermissionRow(code="assessment.run", description="Run assessments"),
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

        # Whitespace-only dismissal reason must fail 422 after reopen
        assert client.post(f"/alerts/{alert_id}/review", headers=headers, json={"action": "reopen", "expected_version": 2}).status_code == 200
        assert client.post(f"/alerts/{alert_id}/review", headers=headers, json={"action": "dismiss", "reason": "   ", "expected_version": 3}).status_code == 422

        # Org member without access to p1 cannot read review history
        no_access_user = ProfileRow(display_name="Dr. NoAccess", status="active")
        db.add(no_access_user)
        db.flush()
        db.add(OrganizationMembershipRow(organization_id=org.id, user_id=no_access_user.id, role_id=role.id, status="active"))
        db.commit()
        active_user["id"] = str(no_access_user.id)
        assert client.get(f"/alerts/{alert_id}/reviews", headers=headers).status_code == 404
    finally:
        app.dependency_overrides.clear()
        db.close()


def test_atomic_rollback_on_audit_failure(monkeypatch) -> None:
    factory = _mem_session_factory()
    db = factory()
    try:
        org = OrganizationRow(slug="clinic-atom", name="Clinic Atom")
        user = ProfileRow(display_name="Dr. Atom", status="active")
        role = RoleRow(name="clinician", description="Clinician")
        p_rev = PermissionRow(code="alert.review", description="Review alerts")
        db.add_all([org, user, role, p_rev])
        db.flush()
        db.add(RolePermissionRow(role_id=role.id, permission_id=p_rev.id))
        db.add(OrganizationMembershipRow(organization_id=org.id, user_id=user.id, role_id=role.id, status="active"))
        patient = PatientRow(organization_id=org.id, display_name="Atom Patient", age=70, egfr=22.0, pregnancy_status="not_pregnant", allergy_status="no_known_allergies")
        db.add(patient)
        db.flush()
        db.add(PatientAccessRow(organization_id=org.id, patient_id=patient.id, user_id=user.id, access_level="write"))
        db.add(PatientMedicationRow(patient_id=patient.id, original_name="Metformin 500mg", normalized_name="metformin", status="active"))
        db.commit()

        a1 = run_and_persist_assessment(db, str(patient.id))
        assert a1 is not None
        alert_id = a1["alerts"][0]["id"]

        def override_db():
            s = factory()
            try:
                yield s
            finally:
                s.close()

        def override_user():
            return AuthenticatedUser(id=str(user.id), email="atom@example.com", role="authenticated")

        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[get_current_user] = override_user

        import app.services.assessment_service as svc_mod

        def _fail_audit(*_args, **_kwargs):
            raise RuntimeError("simulated audit write failure")

        monkeypatch.setattr(svc_mod, "AuditEventRow", _fail_audit)
        client = TestClient(app, raise_server_exceptions=False)
        res = client.post(
            f"/alerts/{alert_id}/review",
            headers={"X-Organization-Id": str(org.id)},
            json={"action": "acknowledge", "expected_version": 1},
        )
        assert res.status_code == 500

        # Alert status and version must NOT have changed (atomic rollback)
        db.expire_all()
        alert_row = db.get(AlertRow, alert_id)
        assert alert_row is not None
        assert alert_row.review_status == "open"
        assert alert_row.version == 1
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
        al = PatientAllergyRow(organization_id=org.id, patient_id=patient.id, substance="penicillin", reaction="anaphylaxis", severity="severe", clinical_status="active", verification_status="confirmed")
        cond = PatientConditionRow(organization_id=org.id, patient_id=patient.id, condition_name="CKD Stage 4", clinical_status="active", verification_status="confirmed")
        obs = ClinicalObservationRow(organization_id=org.id, patient_id=patient.id, observation_type="egfr", value_numeric=28.0, unit="mL/min/1.73m2", observed_at=datetime(2026, 12, 1, 10, 0, tzinfo=UTC))
        med = PatientMedicationRow(patient_id=patient.id, original_name="Metformin 500mg", normalized_name="metformin", strength="500 mg", dose="500 mg", frequency="BD", route="oral", source="clinician", status="active")
        db.add_all([al, cond, obs, med])
        db.commit()

        # Run initial assessment -> 1 med so interactions/duplicates traces are "skipped"
        orch_ok = run_clinical_orchestration(db, patient)
        outcomes = {t.domain: t.outcome for t in orch_ok.traces}
        assert outcomes["interaction"] == "skipped"
        assert outcomes["duplicate"] == "skipped"
        assert outcomes["context"] == "triggered"
        assert outcomes["medication_expansion"] == "triggered"
        assert outcomes["prioritizer"] == "triggered"

        persisted = run_and_persist_assessment(db, str(patient.id))
        assert persisted is not None
        assert persisted["assessment_completeness"] == "complete"
        assert persisted["summary"]["rule_manifest"]["EVALUATOR-RENAL"] == "5.5.0"
        assert persisted["clinical_context"]["allergies"][0]["reaction"] == "anaphylaxis"
        assert persisted["clinical_context"]["conditions"][0]["condition_name"] == "CKD Stage 4"
        assert persisted["clinical_context"]["observations"][0]["value_numeric"] == 28.0

        snap_row = db.scalar(select(AssessmentMedicationSnapshotRow).where(AssessmentMedicationSnapshotRow.assessment_id == persisted["id"]))
        assert snap_row is not None
        snap_data = json.loads(snap_row.snapshot_json)
        assert snap_data["route"] == "oral"
        assert snap_data["source"] == "clinician"
        assert snap_data["dose"] == "500 mg"
        assert snap_data["frequency"] == "BD"

        # Engine-generated explanation must NOT be labelled governed_clinical_evidence
        ev_types = {
            ev.evidence_type
            for ev in db.scalars(select(ClinicalEvidenceRow).where(ClinicalEvidenceRow.assessment_id == persisted["id"])).all()
        }
        assert "engine_generated_explanation" in ev_types

        # Mutate live patient eGFR, med, allergy, condition, and observation -> historical snapshot remains immutable!
        patient.egfr = 90.0
        med.dose = "1000 mg"
        med.route = "iv"
        med.frequency = "OD"
        al.reaction = "mild rash"
        al.verification_status = "refuted"
        cond.clinical_status = "resolved"
        obs.value_numeric = 90.0
        db.commit()

        reloaded = get_assessment(db, persisted["id"])
        assert reloaded is not None
        assert reloaded["clinical_context"]["demographics"]["egfr"] == 28.0
        assert reloaded["clinical_context"]["allergies"][0]["reaction"] == "anaphylaxis"
        assert reloaded["clinical_context"]["conditions"][0]["clinical_status"] == "active"
        assert reloaded["clinical_context"]["observations"][0]["value_numeric"] == 28.0
        reloaded_snap = json.loads(
            db.scalar(select(AssessmentMedicationSnapshotRow).where(AssessmentMedicationSnapshotRow.assessment_id == persisted["id"])).snapshot_json  # type: ignore[union-attr]
        )
        assert reloaded_snap["dose"] == "500 mg"
        assert reloaded_snap["route"] == "oral"

        # Simulate failures in context builder, polypharmacy, and prioritizer -> partial_incomplete + sanitized reasons
        def _boom(*_args, **_kwargs):
            raise RuntimeError("sensitive internal traceback detail")

        monkeypatch.setattr(orch_mod, "evaluate_renal_dose_safety", _boom)
        monkeypatch.setattr(orch_mod, "build_polypharmacy_intelligence", _boom)
        monkeypatch.setattr(orch_mod, "prioritize_clinical_findings", _boom)
        partial = run_and_persist_assessment(db, str(patient.id))
        assert partial is not None
        assert partial["assessment_completeness"] == "partial_incomplete"
        assert "renal_evaluator_failed" in partial["incomplete_reasons"]
        assert "polypharmacy_evaluator_failed" in partial["incomplete_reasons"]
        assert "prioritizer_failed" in partial["incomplete_reasons"]
        assert "sensitive internal traceback" not in json.dumps(partial)
        assert "incomplete" in partial["no_issue_statement"].lower()
    finally:
        db.close()


def test_governed_evidence_source_version_distinct_from_rule_version() -> None:
    db = _mem_session_factory()()
    try:
        seed_default_clinical_evidence_and_interactions(db, auto_approve=True)
        org = OrganizationRow(slug="clinic-srcver", name="Clinic SrcVer")
        db.add(org)
        db.flush()
        patient = PatientRow(organization_id=org.id, display_name="SrcVer Patient", age=65, egfr=70.0, pregnancy_status="not_pregnant", allergy_status="no_known_allergies")
        db.add(patient)
        db.flush()
        db.add_all(
            [
                PatientMedicationRow(patient_id=patient.id, original_name="Warfarin 5mg", normalized_name="warfarin", status="active"),
                PatientMedicationRow(patient_id=patient.id, original_name="Ibuprofen 400mg", normalized_name="ibuprofen", status="active"),
            ]
        )
        db.commit()

        res = run_and_persist_assessment(db, str(patient.id))
        assert res is not None
        gov_rows = list(
            db.scalars(
                select(ClinicalEvidenceRow).where(
                    ClinicalEvidenceRow.assessment_id == res["id"],
                    ClinicalEvidenceRow.evidence_type == "governed_clinical_evidence",
                )
            ).all()
        )
        assert len(gov_rows) >= 1
        assert gov_rows[0].source_version == "2026-Q4"
        payload = json.loads(gov_rows[0].payload_json)
        assert payload["rule_version"] == "1.0.0"
        assert gov_rows[0].source_version != payload["rule_version"]
    finally:
        db.close()


def test_contraindication_import_failure_marks_incomplete(monkeypatch) -> None:
    import builtins
    import sys

    db = _mem_session_factory()()
    try:
        org = OrganizationRow(slug="clinic-imp", name="Clinic Imp")
        db.add(org)
        db.flush()
        patient = PatientRow(organization_id=org.id, display_name="Imp Patient", age=50, egfr=80.0)
        db.add(patient)
        db.flush()
        db.add(PatientMedicationRow(patient_id=patient.id, original_name="Warfarin 5mg", normalized_name="warfarin", status="active"))
        db.commit()

        saved_mod = sys.modules.pop("app.clinical.contraindications", None)
        real_import = builtins.__import__

        def _fail_import(name, globals=None, locals=None, fromlist=(), level=0):
            if "contraindications" in name:
                raise ImportError("simulated contraindications module load failure")
            return real_import(name, globals, locals, fromlist, level)

        monkeypatch.setattr(builtins, "__import__", _fail_import)
        try:
            orch = run_clinical_orchestration(db, patient)
        finally:
            if saved_mod is not None:
                sys.modules["app.clinical.contraindications"] = saved_mod

        assert orch.is_incomplete is True
        assert "contraindication_evaluator_failed" in orch.incomplete_reasons
        ci_trace = next(t for t in orch.traces if t.rule_code == "EVALUATOR-CONTRAINDICATIONS")
        assert ci_trace.outcome == "failed"
        assert ci_trace.error_message == "contraindication_evaluator_failed"
    finally:
        db.close()


def test_compare_assessments_rule_and_evidence_version_changes_and_uncertain_multiplicity() -> None:
    db = _mem_session_factory()()
    try:
        org = OrganizationRow(slug="clinic-cmpv", name="Clinic CmpV")
        db.add(org)
        db.flush()
        patient = PatientRow(organization_id=org.id, display_name="CmpV Patient", age=60, egfr=70.0)
        db.add(patient)
        db.flush()

        base_assess = AssessmentRow(
            patient_id=patient.id,
            reference_version="v1",
            summary_json=json.dumps({"assessment_completeness": "complete"}),
            disclaimer="Clinician decides.",
            no_issue_statement="None.",
        )
        curr_assess = AssessmentRow(
            patient_id=patient.id,
            reference_version="v2",
            summary_json=json.dumps({"assessment_completeness": "complete"}),
            disclaimer="Clinician decides.",
            no_issue_statement="None.",
        )
        db.add_all([base_assess, curr_assess])
        db.flush()

        base_alert = AlertRow(
            assessment_id=base_assess.id,
            issue_type="interaction",
            severity="high",
            rule_id="DDI-WARFARIN-NSAID",
            reference_version="1.0.0",
            med_ids_json='["m1","m2"]',
            med_names_json='["Warfarin","Ibuprofen"]',
            match_confidences_json="[0.95]",
            suggested_action="Avoid",
            reasoning_json='{"ingredients":["ibuprofen","warfarin"]}',
        )
        curr_alert = AlertRow(
            assessment_id=curr_assess.id,
            issue_type="interaction",
            severity="high",
            rule_id="DDI-WARFARIN-NSAID",
            reference_version="2.0.0",
            med_ids_json='["m1","m2"]',
            med_names_json='["Warfarin","Ibuprofen"]',
            match_confidences_json="[0.95]",
            suggested_action="Avoid",
            reasoning_json='{"ingredients":["ibuprofen","warfarin"]}',
        )
        # Extra duplicate same-signature alert in current to test multiplicity -> uncertain_findings
        extra_curr = AlertRow(
            assessment_id=curr_assess.id,
            issue_type="interaction",
            severity="high",
            rule_id="DDI-WARFARIN-NSAID",
            reference_version="2.0.0",
            med_ids_json='["m1","m2"]',
            med_names_json='["Warfarin","Ibuprofen"]',
            match_confidences_json="[0.95]",
            suggested_action="Avoid",
            reasoning_json='{"ingredients":["ibuprofen","warfarin"]}',
        )
        db.add_all([base_alert, curr_alert, extra_curr])
        db.flush()
        db.add_all(
            [
                ClinicalEvidenceRow(assessment_id=base_assess.id, alert_id=base_alert.id, evidence_type="governed_clinical_evidence", source_name="DailyMed", source_version="2026-Q3", locator="Sec 7", summary_text="v1"),
                ClinicalEvidenceRow(assessment_id=curr_assess.id, alert_id=curr_alert.id, evidence_type="governed_clinical_evidence", source_name="DailyMed", source_version="2026-Q4", locator="Sec 7", summary_text="v2"),
            ]
        )
        db.commit()

        # Test 1: multiplicity mismatch routes unmatched to uncertain_findings
        diff_mult = compare_assessments(db, base_assess.id, curr_assess.id)
        assert diff_mult is not None
        assert len(diff_mult["uncertain_findings"]) == 1

        # Remove extra_curr to test 1-to-1 updated rule + updated evidence (not resolved+new!)
        db.delete(extra_curr)
        db.commit()
        diff_ver = compare_assessments(db, base_assess.id, curr_assess.id)
        assert diff_ver is not None
        assert diff_ver["new_findings"] == []
        assert diff_ver["resolved_findings"] == []
        assert len(diff_ver["persistent_findings"]) == 1
        assert len(diff_ver["changed_findings"]) == 1
        chg = diff_ver["changed_findings"][0]
        assert chg["change_type"] == "updated_rule_and_evidence"
        assert chg["previous_version"] == "1.0.0"
        assert chg["current_version"] == "2.0.0"
        assert chg["previous_evidence_versions"] == ["DailyMed@2026-Q3:Sec 7"]
        assert chg["current_evidence_versions"] == ["DailyMed@2026-Q4:Sec 7"]
    finally:
        db.close()
