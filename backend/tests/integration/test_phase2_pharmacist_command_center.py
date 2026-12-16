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
    OrganizationMembershipRow,
    OrganizationRow,
    PatientAccessRow,
    PatientDocumentRow,
    PatientMedicationRow,
    PatientRow,
    PermissionRow,
    PrescriptionMedicationDraftRow,
    PrescriptionProcessingJobRow,
    PrescriptionReviewEventRow,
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


def test_pharmacy_command_center_summary_queue_and_isolation() -> None:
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

    pharma_role_id = str(uuid4())
    db.add(RoleRow(id=pharma_role_id, name="pharmacist", description="Pharmacist"))
    for pcode in ROLE_PERMISSIONS["pharmacist"]:
        db.add(RolePermissionRow(role_id=pharma_role_id, permission_id=perm_ids[pcode]))

    pharma_uid = uuid4()
    patient_uid = uuid4()
    db.add(ProfileRow(id=str(pharma_uid), email="pharma@orga.org", display_name="Pharm Priya", status="active"))
    db.add(ProfileRow(id=str(patient_uid), email="pat@orga.org", display_name="Pat One", status="active"))
    db.add(
        OrganizationMembershipRow(
            id=str(uuid4()),
            organization_id=org_a,
            user_id=str(pharma_uid),
            role_id=pharma_role_id,
            status="active",
        )
    )

    pat_auth = PatientRow(id=str(uuid4()), organization_id=org_a, created_by=str(pharma_uid), display_name="Meera Sharma", age=61)
    pat_unauth = PatientRow(id=str(uuid4()), organization_id=org_a, created_by=str(pharma_uid), display_name="Hidden Patient", age=45)
    pat_org_b = PatientRow(id=str(uuid4()), organization_id=org_b, created_by=str(pharma_uid), display_name="OrgB Patient", age=50)
    db.add_all([pat_auth, pat_unauth, pat_org_b])
    db.add(PatientAccessRow(id=str(uuid4()), organization_id=org_a, patient_id=pat_auth.id, user_id=str(pharma_uid), access_level="write", granted_by=str(pharma_uid)))

    db.add(
        PatientMedicationRow(
            id=str(uuid4()),
            patient_id=pat_auth.id,
            original_name="Glycomet-GP 1",
            status="active",
            resolved_med_id=None,
            resolution_ambiguity=True,
            resolution_status="ambiguous",
            verification_status="unconfirmed",
            verified=False,
        )
    )
    db.add(
        PatientMedicationRow(
            id=str(uuid4()),
            patient_id=pat_unauth.id,
            original_name="Hidden Med",
            status="active",
            resolved_med_id=None,
        )
    )

    digest = hashlib.sha256(b"rx").hexdigest()
    doc1 = PatientDocumentRow(
        id=str(uuid4()),
        organization_id=org_a,
        patient_id=pat_auth.id,
        uploaded_by=str(pharma_uid),
        bucket_id="patient-documents",
        object_path=f"{org_a}/{pat_auth.id}/rx1.pdf",
        original_filename="cardio_rx.pdf",
        content_type="application/pdf",
        size_bytes=128,
        sha256_hex=digest,
        prescriber_name="Dr. Rao",
        status="active",
    )
    doc2 = PatientDocumentRow(
        id=str(uuid4()),
        organization_id=org_a,
        patient_id=pat_auth.id,
        uploaded_by=str(pharma_uid),
        bucket_id="patient-documents",
        object_path=f"{org_a}/{pat_auth.id}/rx2.pdf",
        original_filename="renal_rx.pdf",
        content_type="application/pdf",
        size_bytes=128,
        sha256_hex=digest,
        prescriber_name="Dr. Iyer",
        status="active",
    )
    doc_hidden = PatientDocumentRow(
        id=str(uuid4()),
        organization_id=org_a,
        patient_id=pat_unauth.id,
        uploaded_by=str(pharma_uid),
        bucket_id="patient-documents",
        object_path=f"{org_a}/{pat_unauth.id}/rx3.pdf",
        original_filename="hidden_rx.pdf",
        content_type="application/pdf",
        size_bytes=128,
        sha256_hex=digest,
        status="active",
    )
    db.add_all([doc1, doc2, doc_hidden])

    job1 = PrescriptionProcessingJobRow(
        id=str(uuid4()),
        organization_id=org_a,
        patient_id=pat_auth.id,
        document_id=doc1.id,
        requested_by=str(pharma_uid),
        status="needs_review",
        attempt_count=1,
    )
    job2 = PrescriptionProcessingJobRow(
        id=str(uuid4()),
        organization_id=org_a,
        patient_id=pat_auth.id,
        document_id=doc2.id,
        requested_by=str(pharma_uid),
        status="failed",
        attempt_count=3,
    )
    job_hidden = PrescriptionProcessingJobRow(
        id=str(uuid4()),
        organization_id=org_a,
        patient_id=pat_unauth.id,
        document_id=doc_hidden.id,
        requested_by=str(pharma_uid),
        status="needs_review",
        attempt_count=1,
    )
    db.add_all([job1, job2, job_hidden])
    db.flush()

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

        # 1. Summary reflects ONLY authorized patients in Org A
        r_sum = client.get("/pharmacy/summary", headers={"X-Organization-ID": org_a})
        assert r_sum.status_code == 200
        s = r_sum.json()
        assert s["counts"]["pending_reviews"] == 1
        assert s["counts"]["failed_jobs"] == 1
        assert s["counts"]["unresolved_identities"] == 1
        assert len(s["recent_review_activity"]) == 1
        assert s["recent_review_activity"][0]["reviewer_name"] == "Pharm Priya"

        # 2. Queue search, filter, and pagination
        r_q = client.get("/pharmacy/prescription-queue?status=active&limit=1&offset=0", headers={"X-Organization-ID": org_a})
        assert r_q.status_code == 200
        q_data = r_q.json()
        assert q_data["total"] == 2
        assert len(q_data["items"]) == 1

        r_search = client.get("/pharmacy/prescription-queue?q=cardio_rx", headers={"X-Organization-ID": org_a})
        assert r_search.status_code == 200
        assert r_search.json()["total"] == 1
        assert r_search.json()["items"][0]["draft_count"] == 1
        assert r_search.json()["items"][0]["pending_draft_count"] == 1

        # 3. Unresolved identities endpoint
        r_unres = client.get("/pharmacy/unresolved-identities", headers={"X-Organization-ID": org_a})
        assert r_unres.status_code == 200
        assert len(r_unres.json()) == 1
        assert r_unres.json()[0]["original_name"] == "Glycomet-GP 1"

        # 4. Cross-organization rejection (403)
        r_orgb = client.get("/pharmacy/summary", headers={"X-Organization-ID": org_b})
        assert r_orgb.status_code == 403

        # 5. Unauthorized patient user rejected (403)
        current["user"] = AuthenticatedUser(id=patient_uid, email="pat@orga.org", role="authenticated")
        r_pat = client.get("/pharmacy/summary", headers={"X-Organization-ID": org_a})
        assert r_pat.status_code == 403
    finally:
        app.dependency_overrides.clear()
