from __future__ import annotations

import hashlib
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.portal import (
    download_my_patient_document,
    get_my_patient_record,
    get_my_prescription_job_detail,
    retry_my_prescription_job,
)
from app.auth.dependencies import get_current_user
from app.auth.schemas import AuthenticatedUser
from app.authorization.catalogue import PERMISSIONS, ROLE_PERMISSIONS
from app.authorization.permissions import load_authorization_context
from app.db.models import (
    AuditEventRow,
    Base,
    OrganizationMembershipRow,
    OrganizationRow,
    PatientAccessRow,
    PatientDocumentRow,
    PatientMedicationRow,
    PatientRow,
    PatientUserLinkRow,
    PermissionRow,
    PrescriptionExtractionRow,
    PrescriptionMedicationDraftRow,
    PrescriptionProcessingJobRow,
    PrescriptionReconciliationRow,
    ProfileRow,
    RolePermissionRow,
    RoleRow,
)
from app.db.session import get_db
from app.main import app
from app.prescriptions.ocr.contracts import OCRDocumentResult, OCRPageResult, OCRTextBlock
from app.prescriptions.review.schemas import DraftDecisionRequest, PrescriptionVerificationRequest
from app.prescriptions.review.service import decide_draft, submit_prescription_verification
from app.prescriptions.worker import claim_next_prescription_job, process_claimed_job


def _mem_db() -> Session:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)()


def _seed_rbac_and_users(db: Session) -> dict[str, object]:
    org_id = str(uuid4())
    db.add(OrganizationRow(id=org_id, name="MediSentry Hospital", slug=f"ms-{org_id[:8]}", status="active"))

    perm_ids: dict[str, str] = {}
    for code, desc in PERMISSIONS.items():
        pid = str(uuid4())
        perm_ids[code] = pid
        db.add(PermissionRow(id=pid, code=code, description=desc))

    role_ids: dict[str, str] = {}
    for role_name in ("pharmacist", "reviewer", "clinician"):
        rid = str(uuid4())
        role_ids[role_name] = rid
        db.add(RoleRow(id=rid, name=role_name, description=role_name))
        for pcode in ROLE_PERMISSIONS[role_name]:
            db.add(RolePermissionRow(role_id=rid, permission_id=perm_ids[pcode]))

    pharma_uid = uuid4()
    reviewer_uid = uuid4()
    patient_uid = uuid4()
    other_patient_uid = uuid4()

    db.add(ProfileRow(id=str(pharma_uid), email="pharma@ms.org", display_name="Pharmacist One", status="active"))
    db.add(ProfileRow(id=str(reviewer_uid), email="rev@ms.org", display_name="Reviewer One", status="active"))
    db.add(ProfileRow(id=str(patient_uid), email="pat@ms.org", display_name="Patient One", status="active"))
    db.add(ProfileRow(id=str(other_patient_uid), email="other@ms.org", display_name="Other Patient", status="active"))

    db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_id, user_id=str(pharma_uid), role_id=role_ids["pharmacist"], status="active"))
    db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_id, user_id=str(reviewer_uid), role_id=role_ids["reviewer"], status="active"))

    patient = PatientRow(
        id=str(uuid4()),
        organization_id=org_id,
        created_by=str(pharma_uid),
        display_name="Asha Rao",
        age=54,
    )
    db.add(patient)
    db.add(PatientAccessRow(id=str(uuid4()), organization_id=org_id, patient_id=patient.id, user_id=str(pharma_uid), access_level="write", granted_by=str(pharma_uid)))
    db.add(PatientAccessRow(id=str(uuid4()), organization_id=org_id, patient_id=patient.id, user_id=str(reviewer_uid), access_level="read", granted_by=str(pharma_uid)))
    db.add(
        PatientUserLinkRow(
            id=str(uuid4()),
            organization_id=org_id,
            patient_id=patient.id,
            user_id=str(patient_uid),
            verification_status="verified",
            verified_by=str(pharma_uid),
        )
    )

    sample_bytes = b"%PDF-1.4\n%fake-prescription-bytes"
    doc = PatientDocumentRow(
        id=str(uuid4()),
        organization_id=org_id,
        patient_id=patient.id,
        uploaded_by=str(patient_uid),
        bucket_id="patient-documents",
        object_path=f"{org_id}/{patient.id}/rx.pdf",
        original_filename="rx_cardio.pdf",
        content_type="application/pdf",
        size_bytes=len(sample_bytes),
        sha256_hex=hashlib.sha256(sample_bytes).hexdigest(),
        status="active",
    )
    db.add(doc)
    job = PrescriptionProcessingJobRow(
        id=str(uuid4()),
        organization_id=org_id,
        patient_id=patient.id,
        document_id=doc.id,
        requested_by=str(patient_uid),
        status="queued",
        attempt_count=0,
    )
    db.add(job)
    db.commit()
    return {
        "org_id": org_id,
        "pharma_uid": pharma_uid,
        "reviewer_uid": reviewer_uid,
        "patient_uid": patient_uid,
        "other_patient_uid": other_patient_uid,
        "patient": patient,
        "doc": doc,
        "job": job,
        "sample_bytes": sample_bytes,
    }


def test_least_privilege_rbac_for_prescription_review_and_verify() -> None:
    db = _mem_db()
    data = _seed_rbac_and_users(db)
    org_id = str(data["org_id"])
    patient: PatientRow = data["patient"]  # type: ignore[assignment]
    job: PrescriptionProcessingJobRow = data["job"]  # type: ignore[assignment]

    current = {"user": AuthenticatedUser(id=data["patient_uid"], email="pat@ms.org", role="authenticated")}  # type: ignore[arg-type]

    def _override_db():
        yield db

    def _override_user():
        return current["user"]

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_current_user] = _override_user
    try:
        client = TestClient(app)

        # Patient cannot access staff review workspace or verification
        r_pat_review = client.get(
            f"/patients/{patient.id}/prescription-jobs/{job.id}/review",
            headers={"X-Organization-ID": org_id},
        )
        assert r_pat_review.status_code == 403

        r_pat_verify = client.post(
            f"/patients/{patient.id}/prescription-jobs/{job.id}/verification",
            headers={"X-Organization-ID": org_id},
            json={"decision": "approved", "patient_identity_confirmed": True},
        )
        assert r_pat_verify.status_code == 403

        # Reviewer has prescription.review, NOT prescription.verify
        current["user"] = AuthenticatedUser(id=data["reviewer_uid"], email="rev@ms.org", role="authenticated")  # type: ignore[arg-type]
        r_rev_workspace = client.get(
            f"/patients/{patient.id}/prescription-jobs/{job.id}/review",
            headers={"X-Organization-ID": org_id},
        )
        assert r_rev_workspace.status_code == 200

        r_rev_verify = client.post(
            f"/patients/{patient.id}/prescription-jobs/{job.id}/verification",
            headers={"X-Organization-ID": org_id},
            json={"decision": "approved", "patient_identity_confirmed": True},
        )
        assert r_rev_verify.status_code == 403

        # Pharmacist has prescription.review, prescription.reconcile, and prescription.verify
        current["user"] = AuthenticatedUser(id=data["pharma_uid"], email="pharma@ms.org", role="authenticated")  # type: ignore[arg-type]
        r_pharma_workspace = client.get(
            f"/patients/{patient.id}/prescription-jobs/{job.id}/review",
            headers={"X-Organization-ID": org_id},
        )
        assert r_pharma_workspace.status_code == 200
    finally:
        app.dependency_overrides.clear()


def test_cross_role_lifecycle_ocr_to_verified_patient_history_and_retry() -> None:
    db = _mem_db()
    data = _seed_rbac_and_users(db)
    org_id = str(data["org_id"])
    patient: PatientRow = data["patient"]  # type: ignore[assignment]
    doc: PatientDocumentRow = data["doc"]  # type: ignore[assignment]
    job: PrescriptionProcessingJobRow = data["job"]  # type: ignore[assignment]
    sample_bytes: bytes = data["sample_bytes"]  # type: ignore[assignment]

    patient_user = AuthenticatedUser(id=data["patient_uid"], email="pat@ms.org", role="authenticated")  # type: ignore[arg-type]
    other_user = AuthenticatedUser(id=data["other_patient_uid"], email="other@ms.org", role="authenticated")  # type: ignore[arg-type]
    pharma_ctx = load_authorization_context(db, data["pharma_uid"], UUID(org_id))  # type: ignore[arg-type]

    # Seed an unconfirmed patient-reported medication: must stay out of verified `medications`
    db.add(
        PatientMedicationRow(
            id=str(uuid4()),
            patient_id=patient.id,
            original_name="Self-reported Vitamin D",
            normalized_name="Vitamin D",
            dose="1000 IU",
            status="active",
            source="patient_reported",
            verified=False,
            verification_status="unconfirmed",
            medication_kind="reported",
        )
    )
    db.commit()

    record_before = get_my_patient_record(patient.id, patient_user, db)
    assert record_before["medications"] == []
    assert len(record_before["unconfirmed_medications"]) == 1

    # Run OCR worker with fake provider + mocked storage/preprocessing
    fake_ocr = OCRDocumentResult(
        document_id=doc.id,
        engine_name="paddleocr",
        engine_version="test-1",
        model_version="v1",
        preprocessing_profile="basic",
        status="completed",
        total_processing_time_ms=120,
        pages=[
            OCRPageResult(
                page_number=1,
                full_text="1. Tab Metformin 500 mg BD\n2. Tab UnknownXYZ 10 mg OD",
                mean_confidence=0.94,
                processing_time_ms=120,
                status="completed",
                blocks=[
                    OCRTextBlock(text="Tab Metformin 500 mg BD", confidence=0.95, bounding_box=[10, 10, 100, 30], page_number=1, reading_order=1),
                    OCRTextBlock(text="Tab UnknownXYZ 10 mg OD", confidence=0.80, bounding_box=[10, 40, 100, 60], page_number=1, reading_order=2),
                ],
            )
        ],
    )
    fake_provider = MagicMock()
    fake_provider.process_document.return_value = fake_ocr

    class _FakePrepCtx:
        def __init__(self) -> None:
            self.pages = [
                SimpleNamespace(
                    page_number=1,
                    image_path=Path("page1.png"),
                    width=800,
                    height=1000,
                    quality=SimpleNamespace(dpi=200, rotation_detected=0, skew_angle=0.0),
                    transformations_applied=[],
                    preprocess_profile="basic",
                )
            ]

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

    claimed = claim_next_prescription_job(db)
    assert claimed is not None

    with (
        patch("app.prescriptions.worker.download_document_bytes_verified", return_value=sample_bytes),
        patch("app.prescriptions.worker.get_ocr_provider", return_value=fake_provider),
        patch("app.prescriptions.worker.preprocess_document_bytes", return_value=_FakePrepCtx()),
    ):
        processed = process_claimed_job(db, claimed)

    assert processed.status == "needs_review", f"{processed.error_code}: {processed.error_message_sanitized}"

    # Patient sees OCR drafts in portal job detail, but verified medications is still empty
    portal_job = get_my_prescription_job_detail(patient.id, job.id, patient_user, db)
    assert portal_job["job"]["status"] == "needs_review"
    assert len(portal_job["medication_drafts"]) == 2
    assert get_my_patient_record(patient.id, patient_user, db)["medications"] == []

    drafts = db.scalars(
        select(PrescriptionMedicationDraftRow)
        .where(PrescriptionMedicationDraftRow.job_id == job.id)
        .order_by(PrescriptionMedicationDraftRow.line_index.asc())
    ).all()
    assert len(drafts) == 2

    # Approve first draft (with override since no catalogue seeded in this test), reject second draft
    decide_draft(
        db,
        pharma_ctx,
        patient.id,
        job.id,
        drafts[0].id,
        DraftDecisionRequest(decision="approved", override_incomplete=True, reason="Confirmed against Rx"),
    )
    decide_draft(
        db,
        pharma_ctx,
        patient.id,
        job.id,
        drafts[1].id,
        DraftDecisionRequest(decision="rejected", reason="Illegible noise line"),
    )

    ws_applied = submit_prescription_verification(
        db,
        pharma_ctx,
        patient.id,
        job.id,
        PrescriptionVerificationRequest(
            decision="approved",
            patient_identity_confirmed=True,
            apply_reconciliation=True,
            notes="Verified by pharmacist",
        ),
    )
    assert ws_applied["job"]["status"] == "applied"
    assert ws_applied["reconciliation"] is not None

    # Idempotency check: calling verification again does not duplicate PatientMedicationRow
    submit_prescription_verification(
        db,
        pharma_ctx,
        patient.id,
        job.id,
        PrescriptionVerificationRequest(
            decision="approved",
            patient_identity_confirmed=True,
            apply_reconciliation=True,
            notes="Verified by pharmacist",
        ),
    )

    record_after = get_my_patient_record(patient.id, patient_user, db)
    assert len(record_after["medications"]) == 1
    assert "Metformin" in record_after["medications"][0]["name"]
    assert record_after["medications"][0]["verified"] is True
    assert record_after["medications"][0]["verification_status"] == "verified"
    # Unconfirmed Vitamin D stays in unconfirmed_medications; rejected draft is never added
    assert len(record_after["unconfirmed_medications"]) == 1

    # Secure document download: linked patient succeeds with audit, unlinked user gets 403
    fake_storage = MagicMock()
    fake_storage.storage.from_.return_value.create_signed_url.return_value = {
        "signedURL": "https://storage.example/signed/rx.pdf?token=abc"
    }
    req_mock = SimpleNamespace(client=SimpleNamespace(host="127.0.0.1"), headers={"user-agent": "pytest"})
    with patch("app.storage.service._storage_client", return_value=fake_storage):
        dl = download_my_patient_document(patient.id, doc.id, req_mock, patient_user, db, None)  # type: ignore[arg-type]
    assert dl["signed_url"].startswith("https://storage.example/")

    with pytest.raises(HTTPException) as exc_other:
        download_my_patient_document(patient.id, doc.id, req_mock, other_user, db, None)  # type: ignore[arg-type]
    assert exc_other.value.status_code == 403

    # Retry lifecycle: recoverable failure re-queues preserving prior extraction; permanent failure returns 422
    job_perm = PrescriptionProcessingJobRow(
        id=str(uuid4()),
        organization_id=org_id,
        patient_id=patient.id,
        document_id=doc.id,
        requested_by=str(patient_user.id),
        status="failed",
        attempt_count=1,
        error_code="DOCUMENT_VALIDATION_ERROR",
        error_message_sanitized="Invalid PDF",
    )
    job_rec = PrescriptionProcessingJobRow(
        id=str(uuid4()),
        organization_id=org_id,
        patient_id=patient.id,
        document_id=doc.id,
        requested_by=str(patient_user.id),
        status="failed",
        attempt_count=3,
        error_code="TRANSIENT_INFRASTRUCTURE_ERROR",
        error_message_sanitized="Temporary storage timeout",
    )
    db.add_all([job_perm, job_rec])
    db.commit()

    with pytest.raises(HTTPException) as exc_perm:
        retry_my_prescription_job(patient.id, job_perm.id, patient_user, db)
    assert exc_perm.value.status_code == 422

    retried = retry_my_prescription_job(patient.id, job_rec.id, patient_user, db)
    assert retried["status"] == "queued"
    assert retried["attempt_count"] == 0
    assert db.scalar(select(PrescriptionExtractionRow).where(PrescriptionExtractionRow.job_id == job.id)) is not None
    assert db.scalar(select(PrescriptionReconciliationRow).where(PrescriptionReconciliationRow.job_id == job.id)) is not None
    assert db.scalar(select(AuditEventRow).where(AuditEventRow.action == "patient_prescription_job_retry")) is not None
