from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.authorization.permissions import AuthorizationContext
from app.db.models import (
    AuditEventRow,
    Base,
    OrganizationMembershipRow,
    OrganizationRow,
    PatientAccessRow,
    PatientDocumentRow,
    PatientRow,
    PrescriptionExtractionRow,
    PrescriptionMedicationDraftRow,
    PrescriptionPageRow,
    PrescriptionProcessingJobRow,
    ProfileRow,
    RoleRow,
)
from app.prescriptions import service as prescription_service


def _mem_session() -> Session:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)()


def _seed_context(db: Session) -> tuple[AuthorizationContext, AuthorizationContext, PatientRow, PatientDocumentRow]:
    org_id = str(uuid4())
    role_id = str(uuid4())
    user_a = uuid4()
    user_b = uuid4()
    patient_id = str(uuid4())
    doc_id = str(uuid4())

    db.add(OrganizationRow(id=org_id, name="Rx Clinic", slug=f"rx-{org_id[:8]}", status="active"))
    db.add(RoleRow(id=role_id, name="clinician", description="Clinician"))
    db.add(ProfileRow(id=str(user_a), email="rx-a@clinic.org", display_name="Dr. RxA", status="active"))
    db.add(ProfileRow(id=str(user_b), email="rx-b@clinic.org", display_name="Dr. RxB", status="active"))
    db.add(
        OrganizationMembershipRow(
            id=str(uuid4()), organization_id=org_id, user_id=str(user_a), role_id=role_id, status="active"
        )
    )
    db.add(
        OrganizationMembershipRow(
            id=str(uuid4()), organization_id=org_id, user_id=str(user_b), role_id=role_id, status="active"
        )
    )
    patient = PatientRow(
        id=patient_id,
        organization_id=org_id,
        created_by=str(user_a),
        display_name="Asha Devi",
        age=64,
    )
    db.add(patient)
    db.add(
        PatientAccessRow(
            id=str(uuid4()),
            organization_id=org_id,
            patient_id=patient_id,
            user_id=str(user_a),
            access_level="write",
            granted_by=str(user_a),
        )
    )
    doc = PatientDocumentRow(
        id=doc_id,
        organization_id=org_id,
        patient_id=patient_id,
        uploaded_by=str(user_a),
        bucket_id="patient-documents",
        object_path=f"{org_id}/{patient_id}/{doc_id}_rx.png",
        original_filename="rx.png",
        content_type="image/png",
        size_bytes=1024,
        sha256_hex=hashlib.sha256(b"fake-png-bytes").hexdigest(),
        status="active",
    )
    db.add(doc)
    db.commit()

    perms = frozenset({"patient.read", "patient.update", "document.upload", "document.read"})
    ctx_a = AuthorizationContext(
        user_id=user_a,
        organization_id=UUID(org_id),
        membership_id=uuid4(),
        permissions=perms,
        role_keys=frozenset({"clinician"}),
    )
    ctx_b = AuthorizationContext(
        user_id=user_b,
        organization_id=UUID(org_id),
        membership_id=uuid4(),
        permissions=perms,
        role_keys=frozenset({"clinician"}),
    )
    return ctx_a, ctx_b, patient, doc


def test_enqueue_idempotency_conflict_and_audit() -> None:
    db = _mem_session()
    ctx_a, _ctx_b, patient, doc = _seed_context(db)

    job1 = prescription_service.enqueue_prescription_job(
        db, ctx_a, patient.id, doc.id, idempotency_key="rx-key-1"
    )
    assert job1.status == "queued"
    assert job1.attempt_count == 0

    job_same = prescription_service.enqueue_prescription_job(
        db, ctx_a, patient.id, doc.id, idempotency_key="rx-key-1"
    )
    assert job_same.id == job1.id

    with pytest.raises(HTTPException) as exc_info:
        prescription_service.enqueue_prescription_job(
            db, ctx_a, patient.id, doc.id, idempotency_key="rx-key-2"
        )
    assert exc_info.value.status_code == 409

    audit = db.scalar(
        select(AuditEventRow).where(
            AuditEventRow.target_type == "prescription_processing_job",
            AuditEventRow.target_id == job1.id,
        )
    )
    assert audit is not None
    assert audit.action == "create"


def test_patient_isolation_and_archived_guard() -> None:
    db = _mem_session()
    ctx_a, ctx_b, patient, doc = _seed_context(db)

    with pytest.raises(HTTPException) as exc_unauth:
        prescription_service.enqueue_prescription_job(db, ctx_b, patient.id, doc.id)
    assert exc_unauth.value.status_code == 404

    with pytest.raises(HTTPException) as exc_list:
        prescription_service.list_patient_prescription_jobs(db, ctx_b, patient.id)
    assert exc_list.value.status_code == 404

    patient.archived_at = datetime.now(UTC)
    db.commit()
    with pytest.raises(HTTPException) as exc_arch:
        prescription_service.enqueue_prescription_job(db, ctx_a, patient.id, doc.id)
    assert exc_arch.value.status_code == 409


def test_job_detail_returns_separated_confidences() -> None:
    db = _mem_session()
    ctx_a, _ctx_b, patient, doc = _seed_context(db)
    job = prescription_service.enqueue_prescription_job(db, ctx_a, patient.id, doc.id)
    job.status = "needs_review"

    page = PrescriptionPageRow(
        id=str(uuid4()),
        organization_id=job.organization_id,
        patient_id=patient.id,
        job_id=job.id,
        page_number=1,
        width_px=1200,
        height_px=1600,
        dpi=250,
        rotation_deg=0,
        preprocess_profile="grayscale_deskew",
        page_ocr_confidence=0.91,
    )
    extraction = PrescriptionExtractionRow(
        id=str(uuid4()),
        organization_id=job.organization_id,
        patient_id=patient.id,
        job_id=job.id,
        page_id=page.id,
        extraction_version=1,
        extractor_type="deterministic_layout",
        raw_text="Tab Glycomet 500mg BD",
        header_json='{"prescriber": "Dr. Rao"}',
        overall_ocr_confidence=0.91,
    )
    draft = PrescriptionMedicationDraftRow(
        id=str(uuid4()),
        organization_id=job.organization_id,
        patient_id=patient.id,
        job_id=job.id,
        extraction_id=extraction.id,
        page_number=1,
        line_index=0,
        raw_line_text="Tab Glycomet 500mg BD",
        medication_name="Glycomet",
        strength="500 mg",
        dosage_form="tablet",
        frequency="BD",
        ocr_confidence=0.91,
        extraction_confidence=0.88,
        resolution_confidence=0.95,
        resolution_outcome="candidate",
        review_status="pending",
    )
    db.add_all([page, extraction, draft])
    db.commit()

    detail = prescription_service.get_prescription_job_detail(db, ctx_a, patient.id, job.id)
    assert detail["job"]["status"] == "needs_review"
    assert len(detail["pages"]) == 1
    assert len(detail["extractions"]) == 1
    assert detail["extractions"][0]["header"] == {"prescriber": "Dr. Rao"}
    assert len(detail["drafts"]) == 1
    assert detail["drafts"][0]["ocr_confidence"] == 0.91
    assert detail["drafts"][0]["extraction_confidence"] == 0.88
    assert detail["drafts"][0]["resolution_confidence"] == 0.95
    assert detail["reconciliation"] is None


def test_download_document_bytes_verified_checks_sha256(monkeypatch: pytest.MonkeyPatch) -> None:
    db = _mem_session()
    _ctx_a, _ctx_b, _patient, doc = _seed_context(db)

    class _FakeBucket:
        def __init__(self, payload: bytes) -> None:
            self._payload = payload

        def download(self, _path: str) -> bytes:
            return self._payload

    class _FakeStorage:
        def __init__(self, payload: bytes) -> None:
            self._payload = payload

        def from_(self, _bucket: str) -> _FakeBucket:
            return _FakeBucket(self._payload)

    class _FakeClient:
        def __init__(self, payload: bytes) -> None:
            self.storage = _FakeStorage(payload)

    monkeypatch.setattr(prescription_service, "_storage_client", lambda: _FakeClient(b"fake-png-bytes"))
    assert prescription_service.download_document_bytes_verified(doc) == b"fake-png-bytes"

    monkeypatch.setattr(prescription_service, "_storage_client", lambda: _FakeClient(b"tampered-bytes"))
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        prescription_service.download_document_bytes_verified(doc)
