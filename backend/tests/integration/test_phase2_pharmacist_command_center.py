from __future__ import annotations

import hashlib
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.dependencies import get_current_user
from app.auth.schemas import AuthenticatedUser
from app.authorization.catalogue import PERMISSIONS, ROLE_PERMISSIONS
from app.db.models import (
    Base,
    MedicationReconciliationSessionRow,
    OrganizationMembershipRow,
    OrganizationRow,
    PatientAccessRow,
    PatientDocumentRow,
    PatientMedicationRow,
    PatientRow,
    PermissionRow,
    PrescriptionMedicationDraftRow,
    PrescriptionProcessingJobRow,
    PrescriptionReconciliationRow,
    PrescriptionReviewEventRow,
    PrescriptionVerificationRow,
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


def test_pharmacy_command_center_hardening_permissions_counts_and_filtering() -> None:
    db = _mem_db()
    org_a = str(uuid4())
    org_b = str(uuid4())
    db.add(OrganizationRow(id=org_a, name="Org A Hospital", slug=f"orga-{org_a[:8]}", status="active"))
    db.add(OrganizationRow(id=org_b, name="Org B Hospital", slug=f"orgb-{org_b[:8]}", status="active"))

    perm_ids: dict[str, str] = {}
    for code, desc in PERMISSIONS.items():
        pid = str(uuid4())
        perm_ids[code] = pid
        db.add(PermissionRow(id=pid, code=code, description=desc))

    def _make_role(name: str, perm_codes: tuple[str, ...] | frozenset[str]) -> str:
        rid = str(uuid4())
        db.add(RoleRow(id=rid, name=name, description=name))
        for pcode in perm_codes:
            db.add(RolePermissionRow(role_id=rid, permission_id=perm_ids[pcode]))
        return rid

    pharma_role_id = _make_role("pharmacist", ROLE_PERMISSIONS["pharmacist"])
    review_only_role = _make_role("rx_review_only", ("prescription.review",))
    verify_only_role = _make_role("rx_verify_only", ("prescription.verify",))
    reconcile_only_role = _make_role("rx_reconcile_only", ("prescription.reconcile",))
    alert_only_role = _make_role("alert_only", ("alert.review",))

    pharma_uid = uuid4()
    review_uid = uuid4()
    verify_uid = uuid4()
    reconcile_uid = uuid4()
    alert_uid = uuid4()
    patient_uid = uuid4()

    for uid, email, name, rid in (
        (pharma_uid, "pharma@orga.org", "Pharm Priya", pharma_role_id),
        (review_uid, "rev@orga.org", "Rev Only", review_only_role),
        (verify_uid, "ver@orga.org", "Ver Only", verify_only_role),
        (reconcile_uid, "rec@orga.org", "Rec Only", reconcile_only_role),
        (alert_uid, "alt@orga.org", "Alert Only", alert_only_role),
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
    db.add(ProfileRow(id=str(patient_uid), email="pat@orga.org", display_name="Pat One", status="active"))

    # 5 authorized patients (> preview limit of 2) + 1 unauthorized + 1 other org
    auth_patients: list[PatientRow] = []
    for idx in range(5):
        pat = PatientRow(
            id=str(uuid4()),
            organization_id=org_a,
            created_by=str(pharma_uid),
            display_name=f"Meera Sharma {idx + 1}",
            age=60 + idx,
        )
        auth_patients.append(pat)
        db.add(pat)
        db.add(
            PatientAccessRow(
                id=str(uuid4()),
                organization_id=org_a,
                patient_id=pat.id,
                user_id=str(pharma_uid),
                access_level="write",
                granted_by=str(pharma_uid),
            )
        )
    pat_auth = auth_patients[0]
    pat_unauth = PatientRow(id=str(uuid4()), organization_id=org_a, created_by=str(pharma_uid), display_name="Hidden Patient", age=45)
    pat_org_b = PatientRow(id=str(uuid4()), organization_id=org_b, created_by=str(pharma_uid), display_name="OrgB Patient", age=50)
    db.add_all([pat_unauth, pat_org_b])

    # Actionable vs non-actionable medications:
    # 3 actionable unverified/unresolved/ambiguous, plus 3 non-actionable (verified, rejected, discontinued)
    for idx in range(3):
        db.add(
            PatientMedicationRow(
                id=str(uuid4()),
                patient_id=auth_patients[idx].id,
                original_name=f"Glycomet-GP {idx + 1}",
                status="active",
                resolved_med_id=None,
                resolution_ambiguity=True,
                resolution_status="ambiguous",
                verification_status="unconfirmed",
                verified=False,
            )
        )
    # Non-actionable: already verified even though resolved_med_id is None
    db.add(
        PatientMedicationRow(
            id=str(uuid4()),
            patient_id=pat_auth.id,
            original_name="Already Verified Med",
            status="active",
            resolved_med_id=None,
            verification_status="verified",
            verified=True,
        )
    )
    # Non-actionable: rejected
    db.add(
        PatientMedicationRow(
            id=str(uuid4()),
            patient_id=pat_auth.id,
            original_name="Rejected Med",
            status="active",
            resolved_med_id=None,
            verification_status="rejected",
            verified=False,
        )
    )
    # Non-actionable: discontinued
    db.add(
        PatientMedicationRow(
            id=str(uuid4()),
            patient_id=pat_auth.id,
            original_name="Discontinued Med",
            status="discontinued",
            resolved_med_id=None,
            verification_status="unconfirmed",
            verified=False,
        )
    )

    digest = hashlib.sha256(b"rx").hexdigest()
    docs = []
    for fname, pat_id in (
        ("cardio_rx.pdf", pat_auth.id),
        ("renal_rx.pdf", pat_auth.id),
        ("verified_unapplied.pdf", pat_auth.id),
        ("verified_applied.pdf", pat_auth.id),
        ("hidden_rx.pdf", pat_unauth.id),
    ):
        d = PatientDocumentRow(
            id=str(uuid4()),
            organization_id=org_a,
            patient_id=pat_id,
            uploaded_by=str(pharma_uid),
            bucket_id="patient-documents",
            object_path=f"{org_a}/{pat_id}/{fname}",
            original_filename=fname,
            content_type="application/pdf",
            size_bytes=128,
            sha256_hex=digest,
            prescriber_name="Dr. Rao",
            status="active",
        )
        docs.append(d)
        db.add(d)

    job1 = PrescriptionProcessingJobRow(id=str(uuid4()), organization_id=org_a, patient_id=pat_auth.id, document_id=docs[0].id, requested_by=str(pharma_uid), status="needs_review", attempt_count=1)
    job2 = PrescriptionProcessingJobRow(id=str(uuid4()), organization_id=org_a, patient_id=pat_auth.id, document_id=docs[1].id, requested_by=str(pharma_uid), status="failed", attempt_count=3)
    job_ver_unapplied = PrescriptionProcessingJobRow(id=str(uuid4()), organization_id=org_a, patient_id=pat_auth.id, document_id=docs[2].id, requested_by=str(pharma_uid), status="verified", attempt_count=1)
    job_ver_applied = PrescriptionProcessingJobRow(id=str(uuid4()), organization_id=org_a, patient_id=pat_auth.id, document_id=docs[3].id, requested_by=str(pharma_uid), status="verified", attempt_count=1)
    job_hidden = PrescriptionProcessingJobRow(id=str(uuid4()), organization_id=org_a, patient_id=pat_unauth.id, document_id=docs[4].id, requested_by=str(pharma_uid), status="needs_review", attempt_count=1)
    db.add_all([job1, job2, job_ver_unapplied, job_ver_applied, job_hidden])
    db.flush()

    verif = PrescriptionVerificationRow(
        id=str(uuid4()),
        organization_id=org_a,
        patient_id=pat_auth.id,
        job_id=job_ver_applied.id,
        verified_by=str(pharma_uid),
        decision="approved",
        patient_identity_confirmed=True,
    )
    recon_sess = MedicationReconciliationSessionRow(
        id=str(uuid4()),
        organization_id=org_a,
        patient_id=pat_auth.id,
        started_by=str(pharma_uid),
        status="completed",
    )
    db.add_all([verif, recon_sess])
    db.flush()
    db.add(
        PrescriptionReconciliationRow(
            id=str(uuid4()),
            organization_id=org_a,
            patient_id=pat_auth.id,
            job_id=job_ver_applied.id,
            verification_id=verif.id,
            reconciliation_session_id=recon_sess.id,
            applied_by=str(pharma_uid),
        )
    )

    db.add(
        PrescriptionMedicationDraftRow(
            id=str(uuid4()),
            organization_id=org_a,
            patient_id=pat_auth.id,
            job_id=job1.id,
            extraction_id=str(uuid4()),
            page_number=1,
            line_index=0,
            raw_line_text="Tab Metformin 500mg",
            medication_name="Metformin",
            review_status="pending",
            resolution_outcome="ambiguous",
        )
    )
    db.add(
        PrescriptionReviewEventRow(
            id=str(uuid4()),
            organization_id=org_a,
            patient_id=pat_auth.id,
            job_id=job1.id,
            reviewer_id=str(pharma_uid),
            event_type="field_review",
            field_name="medication_name",
            reason="Opened for review",
            event_version=1,
        )
    )
    db.commit()

    current = {"user": AuthenticatedUser(id=pharma_uid, email="pharma@orga.org", role="authenticated")}

    def _override_db():
        yield db

    def _override_user():
        return current["user"]

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_current_user] = _override_user
    try:
        client = TestClient(app)

        # 1. Summary: exact totals (> preview limit) and pending_reconciliations excludes applied verified jobs
        r_sum = client.get("/pharmacy/summary", headers={"X-Organization-ID": org_a})
        assert r_sum.status_code == 200
        s = r_sum.json()
        assert s["counts"]["pending_reviews"] == 1
        assert s["counts"]["failed_jobs"] == 1
        assert s["counts"]["pending_reconciliations"] == 1
        assert s["counts"]["unresolved_identities"] == 3
        assert s["counts"]["authorized_patients_total"] == 5
        assert len(s["recent_review_activity"]) == 1

        # 2. Unresolved identities: total=3 even when limit=2; excludes verified/rejected/discontinued
        r_unres = client.get("/pharmacy/unresolved-identities?limit=2", headers={"X-Organization-ID": org_a})
        assert r_unres.status_code == 200
        u_data = r_unres.json()
        assert u_data["total"] == 3
        assert len(u_data["items"]) == 2
        assert all(item["verified"] is False for item in u_data["items"])

        # 3. Queue pagination & search
        r_q = client.get("/pharmacy/prescription-queue?status=active&limit=1&offset=0", headers={"X-Organization-ID": org_a})
        assert r_q.status_code == 200
        assert r_q.json()["total"] == 2
        assert len(r_q.json()["items"]) == 1

        # 4. Permission matrix: review-only
        current["user"] = AuthenticatedUser(id=review_uid, email="rev@orga.org", role="authenticated")
        assert client.get("/pharmacy/summary", headers={"X-Organization-ID": org_a}).status_code == 200
        assert client.get("/pharmacy/summary", headers={"X-Organization-ID": org_a}).json()["counts"]["active_safety_alerts"] is None
        assert client.get("/pharmacy/prescription-queue", headers={"X-Organization-ID": org_a}).status_code == 200
        assert client.get("/pharmacy/unresolved-identities", headers={"X-Organization-ID": org_a}).status_code == 200

        # 5. Permission matrix: verify-only
        current["user"] = AuthenticatedUser(id=verify_uid, email="ver@orga.org", role="authenticated")
        r_ver_sum = client.get("/pharmacy/summary", headers={"X-Organization-ID": org_a})
        assert r_ver_sum.status_code == 200
        assert r_ver_sum.json()["recent_review_activity"] is None
        assert r_ver_sum.json()["counts"]["unresolved_identities"] is None
        assert client.get("/pharmacy/prescription-queue", headers={"X-Organization-ID": org_a}).status_code == 200
        assert client.get("/pharmacy/unresolved-identities", headers={"X-Organization-ID": org_a}).status_code == 403

        # 6. Permission matrix: reconcile-only
        current["user"] = AuthenticatedUser(id=reconcile_uid, email="rec@orga.org", role="authenticated")
        assert client.get("/pharmacy/summary", headers={"X-Organization-ID": org_a}).status_code == 200
        assert client.get("/pharmacy/prescription-queue", headers={"X-Organization-ID": org_a}).status_code == 200
        assert client.get("/pharmacy/unresolved-identities", headers={"X-Organization-ID": org_a}).status_code == 200

        # 7. Permission matrix: alert.review-only
        current["user"] = AuthenticatedUser(id=alert_uid, email="alt@orga.org", role="authenticated")
        r_alt_sum = client.get("/pharmacy/summary", headers={"X-Organization-ID": org_a})
        assert r_alt_sum.status_code == 200
        assert r_alt_sum.json()["counts"]["pending_reviews"] is None
        assert r_alt_sum.json()["counts"]["active_safety_alerts"] == 0
        assert client.get("/pharmacy/prescription-queue", headers={"X-Organization-ID": org_a}).status_code == 403
        assert client.get("/pharmacy/unresolved-identities", headers={"X-Organization-ID": org_a}).status_code == 403

        # 8. Cross-org & patient rejection
        assert client.get("/pharmacy/summary", headers={"X-Organization-ID": org_b}).status_code == 403
        current["user"] = AuthenticatedUser(id=patient_uid, email="pat@orga.org", role="authenticated")
        assert client.get("/pharmacy/summary", headers={"X-Organization-ID": org_a}).status_code == 403
    finally:
        app.dependency_overrides.clear()
