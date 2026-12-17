from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.dependencies import get_current_user
from app.auth.schemas import AuthenticatedUser
from app.authorization.catalogue import PERMISSIONS, ROLE_PERMISSIONS
from app.db.models import (
    AlertRow,
    AssessmentRow,
    AuditEventRow,
    Base,
    ClinicalEscalationRow,
    ClinicalObservationRow,
    MedicationChangeRow,
    OperationalNotificationRow,
    OrganizationMembershipRow,
    OrganizationRow,
    PatientAccessRow,
    PatientAllergyRow,
    PatientConditionRow,
    PatientDocumentRow,
    PatientMedicationRow,
    PatientRow,
    PermissionRow,
    ProfileRow,
    RolePermissionRow,
    RoleRow,
)
from app.db.session import get_db
from app.main import app


def _mem_db() -> Session:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)()


def test_phase2_3_to_2_5_reconciliation_escalation_and_patient_context() -> None:
    db = _mem_db()
    org_a = str(uuid4())
    org_b = str(uuid4())
    db.add(OrganizationRow(id=org_a, name="Hospital A", slug=f"ha-{org_a[:8]}", status="active"))
    db.add(OrganizationRow(id=org_b, name="Hospital B", slug=f"hb-{org_b[:8]}", status="active"))

    perm_ids: dict[str, str] = {}
    for code, desc in PERMISSIONS.items():
        pid = str(uuid4())
        perm_ids[code] = pid
        db.add(PermissionRow(id=pid, code=code, description=desc))

    def _role(name: str, perms: tuple[str, ...] | frozenset[str]) -> str:
        rid = str(uuid4())
        db.add(RoleRow(id=rid, name=name, description=name))
        for p in perms:
            db.add(RolePermissionRow(role_id=rid, permission_id=perm_ids[p]))
        return rid

    pharma_role = _role("pharmacist", ROLE_PERMISSIONS["pharmacist"])
    clinician_role = _role("clinician", ROLE_PERMISSIONS["clinician"] | {"alert.review"})
    update_only_role = _role("update_only", ("patient.read", "patient.update"))

    pharma_uid = uuid4()
    clin_uid = uuid4()
    upd_uid = uuid4()
    pat_uid = uuid4()

    for uid, email, name, rid in (
        (pharma_uid, "pharma@ha.org", "Pharm Priya", pharma_role),
        (clin_uid, "clin@ha.org", "Dr. Arjun", clinician_role),
        (upd_uid, "upd@ha.org", "Desk User", update_only_role),
    ):
        db.add(ProfileRow(id=str(uid), email=email, display_name=name, status="active"))
        db.add(
            OrganizationMembershipRow(
                id=str(uuid4()),
                organization_id=org_a,
                user_id=str(uid),
                role_id=rid,
                status="active",
            )
        )
    db.add(ProfileRow(id=str(pat_uid), email="pat@ha.org", display_name="Patient", status="active"))

    patient = PatientRow(
        id=str(uuid4()),
        organization_id=org_a,
        created_by=str(clin_uid),
        display_name="Rameshwar Rao",
        age=73,
        egfr=28.0,
        allergy_status="unknown",
    )
    archived_pat = PatientRow(
        id=str(uuid4()),
        organization_id=org_a,
        created_by=str(clin_uid),
        display_name="Archived Pat",
        age=60,
    )
    db.add_all([patient, archived_pat])
    db.flush()

    now_dt = datetime.now(UTC)
    archived_pat.archived_at = now_dt

    for uid in (pharma_uid, clin_uid, upd_uid):
        db.add(
            PatientAccessRow(
                id=str(uuid4()),
                organization_id=org_a,
                patient_id=patient.id,
                user_id=str(uid),
                access_level="write",
                granted_by=str(clin_uid),
            )
        )
    db.add(
        PatientAccessRow(
            id=str(uuid4()),
            organization_id=org_a,
            patient_id=archived_pat.id,
            user_id=str(pharma_uid),
            access_level="read",
            granted_by=str(clin_uid),
        )
    )

    verified_med = PatientMedicationRow(
        id=str(uuid4()),
        patient_id=patient.id,
        original_name="Metformin 500 mg",
        normalized_name="Metformin",
        dose="500 mg",
        status="active",
        source="clinician",
        verified=True,
        verification_status="verified",
    )
    unconfirmed_med = PatientMedicationRow(
        id=str(uuid4()),
        patient_id=patient.id,
        original_name="Herbal Tonic",
        status="unknown",
        source="patient_reported",
        verified=False,
        verification_status="unconfirmed",
    )
    db.add_all([verified_med, unconfirmed_med])

    db.add(
        PatientAllergyRow(
            id=str(uuid4()),
            organization_id=org_a,
            patient_id=patient.id,
            substance="Penicillin",
            reaction="Rash",
            severity="moderate",
            source="patient_reported",
            verification_status="unconfirmed",
            recorded_by=str(clin_uid),
        )
    )
    db.add(
        PatientConditionRow(
            id=str(uuid4()),
            organization_id=org_a,
            patient_id=patient.id,
            condition_name="CKD Stage 4",
            clinical_status="active",
            source="clinician",
            verification_status="verified",
            recorded_by=str(clin_uid),
        )
    )
    db.add(
        ClinicalObservationRow(
            id=str(uuid4()),
            organization_id=org_a,
            patient_id=patient.id,
            observation_type="egfr",
            value_numeric=28.0,
            unit="mL/min/1.73m2",
            source="clinician",
            verification_status="verified",
            observed_at=now_dt,
            recorded_by=str(clin_uid),
        )
    )
    db.add(
        PatientDocumentRow(
            id=str(uuid4()),
            organization_id=org_a,
            patient_id=patient.id,
            uploaded_by=str(clin_uid),
            bucket_id="patient-documents",
            object_path=f"{org_a}/{patient.id}/doc.pdf",
            original_filename="opd_slip.pdf",
            content_type="application/pdf",
            size_bytes=64,
            sha256_hex=hashlib.sha256(b"opd").hexdigest(),
            status="active",
        )
    )

    assm = AssessmentRow(
        id=str(uuid4()),
        patient_id=patient.id,
        reference_version="1.0",
        completeness_status="complete",
        summary_json='{"highest_severity": "high", "total_alerts": 1}',
        disclaimer="Decision support only.",
        no_issue_statement="Issues detected.",
        triggered_by=str(clin_uid),
    )
    db.add(assm)
    db.flush()
    alert = AlertRow(
        id=str(uuid4()),
        assessment_id=assm.id,
        issue_type="renal",
        severity="high",
        rule_id="RENAL_METFORMIN_LT30",
        reference_version="1.0",
        med_ids_json="[]",
        med_names_json='["Metformin"]',
        match_confidences_json="[1.0]",
        suggested_action="Hold metformin when eGFR < 30",
        score=0.95,
        title="Metformin contraindicated at eGFR 28",
        review_status="open",
        version=1,
    )
    db.add(alert)
    db.commit()

    current = {"user": AuthenticatedUser(id=upd_uid, email="upd@ha.org", role="authenticated")}

    def _override_db():
        yield db

    def _override_user():
        return current["user"]

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_current_user] = _override_user
    try:
        client = TestClient(app)

        # 1. Phase 2.3 Permission Hardening: patient.update-only user CANNOT create reconciliation session
        r_upd_recon = client.post(
            f"/patients/{patient.id}/reconciliations",
            headers={"X-Organization-ID": org_a},
            json={"source_label": "OPD list", "status": "in_progress"},
        )
        assert r_upd_recon.status_code == 403

        # 2. Pharmacist (prescription.reconcile) creates, adds item, reviews, and completes reconciliation
        current["user"] = AuthenticatedUser(id=pharma_uid, email="pharma@ha.org", role="authenticated")
        r_sess = client.post(
            f"/patients/{patient.id}/reconciliations",
            headers={"X-Organization-ID": org_a},
            json={"source_label": "OPD Rx", "status": "in_progress"},
        )
        assert r_sess.status_code == 201
        sess_id = r_sess.json()["id"]

        r_item = client.post(
            f"/patients/{patient.id}/reconciliations/{sess_id}/items",
            headers={"X-Organization-ID": org_a},
            json={"reported_name": "Metformin 500 mg", "patient_medication_id": verified_med.id, "source_type": "prescription"},
        )
        assert r_item.status_code == 201
        item_id = r_item.json()["id"]

        r_rev = client.patch(
            f"/patients/{patient.id}/reconciliations/{sess_id}/items/{item_id}",
            headers={"X-Organization-ID": org_a},
            json={
                "decision": "stop",
                "match_status": "confirmed",
                "patient_medication_id": verified_med.id,
                "decision_reason": "eGFR 28 contraindication",
            },
        )
        assert r_rev.status_code == 200

        r_comp = client.post(
            f"/patients/{patient.id}/reconciliations/{sess_id}/complete",
            headers={"X-Organization-ID": org_a},
            json={"completeness_acknowledged": True, "limitations": "Checked OPD slip"},
        )
        assert r_comp.status_code == 200
        assert r_comp.json()["status"] == "completed"

        # Completed session is immutable
        r_comp_again = client.post(
            f"/patients/{patient.id}/reconciliations/{sess_id}/complete",
            headers={"X-Organization-ID": org_a},
            json={"completeness_acknowledged": True},
        )
        assert r_comp_again.status_code == 409

        db.refresh(verified_med)
        assert verified_med.status == "discontinued"
        assert db.scalar(select(MedicationChangeRow).where(MedicationChangeRow.patient_medication_id == verified_med.id)) is not None

        # 3. Phase 2.4 Safety & Clinician Escalation:
        # Pharmacist CANNOT medically clear (resolve/dismiss) an alert
        r_pharma_resolve = client.post(
            f"/alerts/{alert.id}/review",
            headers={"X-Organization-ID": org_a},
            json={"action": "resolve", "reason": "Trying to clear"},
        )
        assert r_pharma_resolve.status_code == 403

        # Pharmacist creates escalation to Dr. Arjun
        r_esc = client.post(
            f"/alerts/{alert.id}/escalations",
            headers={"X-Organization-ID": org_a},
            json={
                "reason": "eGFR 28 with active Metformin prescription",
                "clinical_summary": "Discontinued during reconciliation; needs prescriber sign-off",
                "assigned_clinician_user_id": str(clin_uid),
                "expected_alert_version": 1,
            },
        )
        assert r_esc.status_code == 201
        esc_id = r_esc.json()["id"]
        assert r_esc.json()["status"] == "open"

        # Pharmacist CANNOT respond to escalation
        r_pharma_resp = client.post(
            f"/alerts/escalations/{esc_id}/respond",
            headers={"X-Organization-ID": org_a},
            json={"action": "respond", "response_note": "Self-approving"},
        )
        assert r_pharma_resp.status_code == 403

        # Escalation visible in /pharmacy/escalations
        r_list_esc = client.get("/pharmacy/escalations", headers={"X-Organization-ID": org_a})
        assert r_list_esc.status_code == 200
        assert len(r_list_esc.json()) == 1
        assert r_list_esc.json()[0]["assigned_clinician_name"] == "Dr. Arjun"

        # Clinician responds & resolves alert
        current["user"] = AuthenticatedUser(id=clin_uid, email="clin@ha.org", role="authenticated")
        r_clin_resp = client.post(
            f"/alerts/escalations/{esc_id}/respond",
            headers={"X-Organization-ID": org_a},
            json={"action": "respond", "response_note": "Confirmed discontinuation; switched to linagliptin"},
        )
        assert r_clin_resp.status_code == 200
        assert r_clin_resp.json()["status"] == "responded"

        r_clin_resolve = client.post(
            f"/alerts/{alert.id}/review",
            headers={"X-Organization-ID": org_a},
            json={"action": "resolve", "reason": "Confirmed alternative therapy"},
        )
        assert r_clin_resolve.status_code == 200
        assert r_clin_resolve.json()["review_status"] == "resolved"

        # Notification & audit persisted
        assert db.scalar(select(OperationalNotificationRow).where(OperationalNotificationRow.resource_id == esc_id)) is not None
        assert db.scalar(select(AuditEventRow).where(AuditEventRow.action == "clinical_escalation_created")) is not None

        # 4. Phase 2.5 Patient Context & Isolation
        current["user"] = AuthenticatedUser(id=pharma_uid, email="pharma@ha.org", role="authenticated")
        r_ctx = client.get(f"/pharmacy/patients/{patient.id}/context", headers={"X-Organization-ID": org_a})
        assert r_ctx.status_code == 200
        ctx = r_ctx.json()
        assert ctx["patient"]["allergy_status"] == "unknown"
        assert len(ctx["verified_medications"]) == 1
        assert len(ctx["unconfirmed_medications"]) == 1
        assert ctx["unconfirmed_medications"][0]["verification_status"] == "unconfirmed"
        assert len(ctx["allergies"]) == 1 and ctx["allergies"][0]["verification_status"] == "unconfirmed"
        assert len(ctx["conditions"]) == 1 and ctx["conditions"][0]["verification_status"] == "verified"
        assert len(ctx["observations"]) == 1
        assert len(ctx["documents"]) == 1
        assert len(ctx["reconciliation_sessions"]) == 1
        assert len(ctx["escalations"]) == 1
        assert ctx["audit_events"] is not None

        # Archived patient, cross-org, and patient user rejected
        assert client.get(f"/pharmacy/patients/{archived_pat.id}/context", headers={"X-Organization-ID": org_a}).status_code == 404
        assert client.get(f"/pharmacy/patients/{patient.id}/context", headers={"X-Organization-ID": org_b}).status_code == 403
        current["user"] = AuthenticatedUser(id=pat_uid, email="pat@ha.org", role="authenticated")
        assert client.get(f"/pharmacy/patients/{patient.id}/context", headers={"X-Organization-ID": org_a}).status_code == 403
    finally:
        app.dependency_overrides.clear()


def test_phase2_6_clinical_safety_hardening_identity_vs_verification_and_escalation_cas() -> None:
    db = _mem_db()
    org_a = str(uuid4())
    db.add(OrganizationRow(id=org_a, name="Hardening Hospital", slug=f"hh-{org_a[:8]}", status="active"))

    perm_ids: dict[str, str] = {}
    for code, desc in PERMISSIONS.items():
        pid = str(uuid4())
        perm_ids[code] = pid
        db.add(PermissionRow(id=pid, code=code, description=desc))

    def _role(name: str, perms: tuple[str, ...] | frozenset[str]) -> str:
        rid = str(uuid4())
        db.add(RoleRow(id=rid, name=name, description=name))
        for p in perms:
            db.add(RolePermissionRow(role_id=rid, permission_id=perm_ids[p]))
        return rid

    reconcile_only_role = _role("reconcile_only", ("patient.read", "prescription.reconcile"))
    clinician_role = _role("clinician", ROLE_PERMISSIONS["clinician"] | {"alert.review"})
    admin_role = _role("clinical_supervisor", ROLE_PERMISSIONS["clinician"] | {"organization.manage"})
    pharma_role = _role("pharmacist", ROLE_PERMISSIONS["pharmacist"])

    rec_uid = uuid4()
    pharma_uid = uuid4()
    clin_a_uid = uuid4()
    clin_b_uid = uuid4()
    admin_uid = uuid4()

    for uid, email, name, rid in (
        (rec_uid, "rec@hh.org", "Rec Only", reconcile_only_role),
        (pharma_uid, "pharma@hh.org", "Pharm P", pharma_role),
        (clin_a_uid, "clina@hh.org", "Dr. A", clinician_role),
        (clin_b_uid, "clinb@hh.org", "Dr. B", clinician_role),
        (admin_uid, "admin@hh.org", "Admin Sup", admin_role),
    ):
        db.add(ProfileRow(id=str(uid), email=email, display_name=name, status="active"))
        db.add(
            OrganizationMembershipRow(
                id=str(uuid4()),
                organization_id=org_a,
                user_id=str(uid),
                role_id=rid,
                status="active",
            )
        )

    patient = PatientRow(
        id=str(uuid4()),
        organization_id=org_a,
        created_by=str(clin_a_uid),
        display_name="Hardening Patient",
        age=65,
    )
    db.add(patient)
    db.flush()
    for uid in (rec_uid, pharma_uid, clin_a_uid, clin_b_uid, admin_uid):
        db.add(
            PatientAccessRow(
                id=str(uuid4()),
                organization_id=org_a,
                patient_id=patient.id,
                user_id=str(uid),
                access_level="write",
                granted_by=str(clin_a_uid),
            )
        )

    assm = AssessmentRow(
        id=str(uuid4()),
        patient_id=patient.id,
        reference_version="1.0",
        completeness_status="complete",
        summary_json='{"highest_severity": "high", "total_alerts": 1}',
        disclaimer="Decision support only.",
        no_issue_statement="Issues detected.",
        triggered_by=str(clin_a_uid),
    )
    db.add(assm)
    db.flush()
    alert = AlertRow(
        id=str(uuid4()),
        assessment_id=assm.id,
        issue_type="interaction",
        severity="high",
        rule_id="INT001",
        reference_version="1.0",
        med_ids_json="[]",
        med_names_json='["Warfarin", "Ibuprofen"]',
        match_confidences_json="[1.0, 1.0]",
        suggested_action="Avoid concurrent NSAID",
        score=0.9,
        title="Warfarin + Ibuprofen",
        review_status="open",
        version=1,
    )
    db.add(alert)
    db.commit()

    current = {"user": AuthenticatedUser(id=rec_uid, email="rec@hh.org", role="authenticated")}

    def _override_db():
        yield db

    def _override_user():
        return current["user"]

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_current_user] = _override_user
    try:
        client = TestClient(app)

        # 1. Reconcile-only user confirms identity on `start` -> resolution_status="confirmed", verified=False!
        r_sess = client.post(
            f"/patients/{patient.id}/reconciliations",
            headers={"X-Organization-ID": org_a},
            json={"source_label": "Patient intake", "status": "in_progress"},
        )
        assert r_sess.status_code == 201
        sess_id = r_sess.json()["id"]

        r_item = client.post(
            f"/patients/{patient.id}/reconciliations/{sess_id}/items",
            headers={"X-Organization-ID": org_a},
            json={"reported_name": "Atorvastatin 20 mg", "source_type": "patient_report"},
        )
        assert r_item.status_code == 201
        item_id = r_item.json()["id"]

        assert (
            client.patch(
                f"/patients/{patient.id}/reconciliations/{sess_id}/items/{item_id}",
                headers={"X-Organization-ID": org_a},
                json={"decision": "start", "match_status": "confirmed", "decision_reason": "Matched catalogue"},
            ).status_code
            == 200
        )
        assert (
            client.post(
                f"/patients/{patient.id}/reconciliations/{sess_id}/complete",
                headers={"X-Organization-ID": org_a},
                json={"completeness_acknowledged": True},
            ).status_code
            == 200
        )
        created_med = db.scalar(select(PatientMedicationRow).where(PatientMedicationRow.patient_id == patient.id))
        assert created_med is not None
        assert created_med.resolution_status == "confirmed"
        assert created_med.verified is False
        assert created_med.verification_status == "unconfirmed"

        # 2. Escalation assigned to Dr. A: Dr. B (unassigned other clinician) gets 403
        current["user"] = AuthenticatedUser(id=pharma_uid, email="pharma@hh.org", role="authenticated")
        r_esc = client.post(
            f"/alerts/{alert.id}/escalations",
            headers={"X-Organization-ID": org_a},
            json={
                "reason": "Need Dr. A sign-off",
                "assigned_clinician_user_id": str(clin_a_uid),
                "expected_alert_version": 1,
            },
        )
        assert r_esc.status_code == 201
        esc_id = r_esc.json()["id"]
        assert r_esc.json()["version"] == 1

        current["user"] = AuthenticatedUser(id=clin_b_uid, email="clinb@hh.org", role="authenticated")
        assert (
            client.post(
                f"/alerts/escalations/{esc_id}/respond",
                headers={"X-Organization-ID": org_a},
                json={"action": "acknowledge", "expected_version": 1},
            ).status_code
            == 403
        )

        # 3. Dr. A acknowledges with idempotency_key, stale version returns 409, repeated acknowledge returns 409
        current["user"] = AuthenticatedUser(id=clin_a_uid, email="clina@hh.org", role="authenticated")
        r_ack = client.post(
            f"/alerts/escalations/{esc_id}/respond",
            headers={"X-Organization-ID": org_a},
            json={"action": "acknowledge", "expected_version": 1, "idempotency_key": "ack-1"},
        )
        assert r_ack.status_code == 200
        assert r_ack.json()["status"] == "acknowledged"
        assert r_ack.json()["version"] == 2

        # Idempotent replay returns same version=2 without error
        r_ack_idem = client.post(
            f"/alerts/escalations/{esc_id}/respond",
            headers={"X-Organization-ID": org_a},
            json={"action": "acknowledge", "expected_version": 1, "idempotency_key": "ack-1"},
        )
        assert r_ack_idem.status_code == 200
        assert r_ack_idem.json()["version"] == 2

        # Repeated acknowledge with new key -> 409 invalid transition
        assert (
            client.post(
                f"/alerts/escalations/{esc_id}/respond",
                headers={"X-Organization-ID": org_a},
                json={"action": "acknowledge", "expected_version": 2, "idempotency_key": "ack-2"},
            ).status_code
            == 409
        )

        # Stale expected_version -> 409
        assert (
            client.post(
                f"/alerts/escalations/{esc_id}/respond",
                headers={"X-Organization-ID": org_a},
                json={"action": "respond", "response_note": "Stale", "expected_version": 1},
            ).status_code
            == 409
        )

        # 4. Supervisor override (Admin Sup) closes escalation
        current["user"] = AuthenticatedUser(id=admin_uid, email="admin@hh.org", role="authenticated")
        r_close = client.post(
            f"/alerts/escalations/{esc_id}/respond",
            headers={"X-Organization-ID": org_a},
            json={"action": "close", "response_note": "Supervisor closed", "expected_version": 2},
        )
        assert r_close.status_code == 200
        assert r_close.json()["status"] == "closed"
        assert r_close.json()["version"] == 3
    finally:
        app.dependency_overrides.clear()


def test_phase3_1_clinician_assignment_validation_and_escalation_splits() -> None:
    db = _mem_db()
    org_a = str(uuid4())
    db.add(OrganizationRow(id=org_a, name="Phase3.1 Hospital", slug=f"p31-{org_a[:8]}", status="active"))

    perm_ids: dict[str, str] = {}
    for code, desc in PERMISSIONS.items():
        pid = str(uuid4())
        perm_ids[code] = pid
        db.add(PermissionRow(id=pid, code=code, description=desc))

    def _role(name: str, perms: tuple[str, ...] | frozenset[str]) -> str:
        rid = str(uuid4())
        db.add(RoleRow(id=rid, name=name, description=name))
        for p in perms:
            db.add(RolePermissionRow(role_id=rid, permission_id=perm_ids[p]))
        return rid

    pharma_role = _role("pharmacist", ROLE_PERMISSIONS["pharmacist"])
    clinician_role = _role("clinician", ROLE_PERMISSIONS["clinician"] | {"alert.review"})

    pharma_uid = uuid4()
    clin_uid = uuid4()
    pat_uid = uuid4()
    for uid, email, name, rid in (
        (pharma_uid, "pharma@p31.org", "Pharm P31", pharma_role),
        (clin_uid, "clin@p31.org", "Dr. P31", clinician_role),
    ):
        db.add(ProfileRow(id=str(uid), email=email, display_name=name, status="active"))
        db.add(
            OrganizationMembershipRow(
                id=str(uuid4()),
                organization_id=org_a,
                user_id=str(uid),
                role_id=rid,
                status="active",
            )
        )
    db.add(ProfileRow(id=str(pat_uid), email="pat@p31.org", display_name="Pat P31", status="active"))

    patient = PatientRow(
        id=str(uuid4()),
        organization_id=org_a,
        created_by=str(clin_uid),
        display_name="Phase 3.1 Patient",
        age=58,
    )
    db.add(patient)
    db.flush()
    for uid in (pharma_uid, clin_uid):
        db.add(
            PatientAccessRow(
                id=str(uuid4()),
                organization_id=org_a,
                patient_id=patient.id,
                user_id=str(uid),
                access_level="write",
                granted_by=str(clin_uid),
            )
        )
    assm = AssessmentRow(
        id=str(uuid4()),
        patient_id=patient.id,
        reference_version="1.0",
        completeness_status="complete",
        summary_json='{"highest_severity": "high", "total_alerts": 1}',
        disclaimer="Decision support only.",
        no_issue_statement="Issues detected.",
        triggered_by=str(clin_uid),
    )
    db.add(assm)
    db.flush()
    alert = AlertRow(
        id=str(uuid4()),
        assessment_id=assm.id,
        issue_type="renal",
        severity="high",
        rule_id="REN001",
        reference_version="1.0",
        med_ids_json="[]",
        med_names_json='["Metformin"]',
        match_confidences_json="[1.0]",
        suggested_action="Adjust dose",
        score=0.9,
        title="Renal Alert",
        review_status="open",
        version=1,
    )
    db.add(alert)
    db.commit()

    current = {"user": AuthenticatedUser(id=pharma_uid, email="pharma@p31.org", role="authenticated")}

    def _override_db():
        yield db

    def _override_user():
        return current["user"]

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_current_user] = _override_user
    try:
        client = TestClient(app)

        # 1. Assignable clinicians list excludes pharmacist, includes clinician
        r_members = client.get("/alerts/assignable-members?permission=assessment.run", headers={"X-Organization-ID": org_a})
        assert r_members.status_code == 200
        member_ids = [m["user_id"] for m in r_members.json()]
        assert str(clin_uid) in member_ids
        assert str(pharma_uid) not in member_ids

        # 2. Assigning pharmacist or patient as responding clinician fails with 422
        assert (
            client.post(
                f"/alerts/{alert.id}/escalations",
                headers={"X-Organization-ID": org_a},
                json={"reason": "Invalid assignee", "assigned_clinician_user_id": str(pharma_uid)},
            ).status_code
            == 422
        )
        assert (
            client.post(
                f"/alerts/{alert.id}/escalations",
                headers={"X-Organization-ID": org_a},
                json={"reason": "Invalid patient assignee", "assigned_clinician_user_id": str(pat_uid)},
            ).status_code
            == 422
        )

        # 3. Unassigned escalation -> appears in status=active, not in status=completed
        r_esc = client.post(
            f"/alerts/{alert.id}/escalations",
            headers={"X-Organization-ID": org_a},
            json={"reason": "Needs any clinician review", "expected_alert_version": 1},
        )
        assert r_esc.status_code == 201
        esc_id = r_esc.json()["id"]

        r_act = client.get("/pharmacy/escalations?status=active", headers={"X-Organization-ID": org_a})
        assert r_act.status_code == 200 and len(r_act.json()) == 1
        r_comp = client.get("/pharmacy/escalations?status=completed", headers={"X-Organization-ID": org_a})
        assert r_comp.status_code == 200 and len(r_comp.json()) == 0

        # 4. Clinician responds -> moves from status=active to status=completed
        current["user"] = AuthenticatedUser(id=clin_uid, email="clin@p31.org", role="authenticated")
        assert (
            client.post(
                f"/alerts/escalations/{esc_id}/respond",
                headers={"X-Organization-ID": org_a},
                json={"action": "respond", "response_note": "Dose adjusted", "expected_version": 1},
            ).status_code
            == 200
        )
        assert len(client.get("/pharmacy/escalations?status=active", headers={"X-Organization-ID": org_a}).json()) == 0
        assert len(client.get("/pharmacy/escalations?status=completed", headers={"X-Organization-ID": org_a}).json()) == 1
    finally:
        app.dependency_overrides.clear()
