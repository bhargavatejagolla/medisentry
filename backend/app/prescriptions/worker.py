from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.exc import DBAPIError, IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.db.models import (
    PatientDocumentRow,
    PrescriptionExtractionRow,
    PrescriptionProcessingJobRow,
)
from app.prescriptions.extraction.service import persist_extraction_for_job
from app.prescriptions.ocr.contracts import OCRProviderError
from app.prescriptions.ocr.preprocessing import preprocess_document_bytes
from app.prescriptions.ocr.quality import PreprocessingProfile
from app.prescriptions.ocr.registry import get_ocr_provider
from app.prescriptions.resolution.service import resolve_drafts_for_job
from app.prescriptions.service import download_document_bytes_verified

DEFAULT_MAX_ATTEMPTS = 3


def compute_retry_backoff_seconds(attempt_count: int) -> int:
    """Bounded exponential backoff (5s, 15s, 45s...)."""
    return int(min(300, 5 * (3 ** max(0, attempt_count - 1))))


def _classify_worker_exception(exc: Exception) -> tuple[str, str, bool]:
    if isinstance(exc, OCRProviderError):
        return exc.code, exc.sanitized_message[:500], exc.retryable
    if isinstance(exc, (OperationalError, DBAPIError, IntegrityError, TimeoutError, ConnectionError)):
        return (
            "TRANSIENT_INFRASTRUCTURE_ERROR",
            "Temporary database or storage error during prescription processing.",
            True,
        )
    if isinstance(exc, ValueError):
        return (
            "DOCUMENT_VALIDATION_ERROR",
            "Document failed integrity or format validation.",
            False,
        )
    return (
        "PROCESSING_ERROR",
        "Prescription processing encountered an unexpected error.",
        False,
    )


def claim_next_prescription_job(
    db: Session,
    *,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
) -> PrescriptionProcessingJobRow | None:
    """Atomically claim the oldest queued job using CAS update (+ SKIP LOCKED on PostgreSQL)."""
    stmt = (
        select(PrescriptionProcessingJobRow.id)
        .where(
            PrescriptionProcessingJobRow.status == "queued",
            PrescriptionProcessingJobRow.attempt_count < max_attempts,
        )
        .order_by(PrescriptionProcessingJobRow.created_at.asc())
        .limit(1)
    )
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        stmt = stmt.with_for_update(skip_locked=True)

    candidate_id = db.scalar(stmt)
    if candidate_id is None:
        return None

    now = datetime.now(UTC)
    res = db.execute(
        update(PrescriptionProcessingJobRow)
        .where(
            PrescriptionProcessingJobRow.id == candidate_id,
            PrescriptionProcessingJobRow.status == "queued",
        )
        .values(
            status="processing",
            attempt_count=PrescriptionProcessingJobRow.attempt_count + 1,
            started_at=now,
            error_code=None,
            error_message_sanitized=None,
        )
    )
    db.commit()
    if getattr(res, "rowcount", 0) != 1:
        return None

    return db.get(PrescriptionProcessingJobRow, candidate_id)


def process_claimed_job(
    db: Session,
    job: PrescriptionProcessingJobRow,
    *,
    provider_name: str | None = None,
    profile: PreprocessingProfile = "basic",
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
) -> PrescriptionProcessingJobRow:
    """Execute OCR -> Phase 8.3 extraction -> Phase 8.4 identity resolution for a claimed job.

    Idempotent on retry: if an extraction already exists for this job, skips OCR/extraction
    and resumes directly at identity resolution without creating duplicate extraction versions.
    """
    try:
        existing_extraction = db.scalar(
            select(PrescriptionExtractionRow.id)
            .where(PrescriptionExtractionRow.job_id == job.id)
            .limit(1)
        )
        if existing_extraction is None:
            document = db.get(PatientDocumentRow, job.document_id)
            if document is None or document.status != "active":
                job.status = "failed"
                job.error_code = "DOCUMENT_UNAVAILABLE"
                job.error_message_sanitized = "Source document is missing or inactive."
                job.completed_at = datetime.now(UTC)
                db.commit()
                return job

            raw_bytes = download_document_bytes_verified(document)
            provider = get_ocr_provider(provider_name)
            with preprocess_document_bytes(
                raw_bytes,
                content_type=document.content_type,
                document_id=document.id,
                profile=profile,
            ) as prep:
                ocr_result = provider.process_document(prep)
                pages_meta = {p.page_number: p for p in prep.pages}
                persist_extraction_for_job(
                    db,
                    job,
                    ocr_result,
                    pages_meta=pages_meta,
                    actor_id=job.requested_by,
                )

        resolve_drafts_for_job(db, job, actor_id=job.requested_by)
        job.status = "needs_review"
        job.completed_at = datetime.now(UTC)
        db.commit()
        db.refresh(job)
        return job

    except Exception as exc:
        db.rollback()
        err_code, err_msg, retryable = _classify_worker_exception(exc)
        fresh = db.get(PrescriptionProcessingJobRow, job.id)
        if fresh is not None:
            fresh.error_code = err_code
            fresh.error_message_sanitized = err_msg
            if retryable and fresh.attempt_count < max_attempts:
                fresh.status = "queued"
            else:
                fresh.status = "failed"
                fresh.completed_at = datetime.now(UTC)
            db.commit()
            return fresh
        raise
