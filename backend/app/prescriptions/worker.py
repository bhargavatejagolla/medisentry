from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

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
NON_RETRYABLE_ERROR_CODES = frozenset({
    "DOCUMENT_VALIDATION_ERROR",
    "DOCUMENT_UNAVAILABLE",
    "UNREADABLE_DOCUMENT",
    "DOCUMENT_CORRUPTED",
    "REUPLOAD_REQUIRED",
})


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
        cas_res = db.execute(
            update(PrescriptionProcessingJobRow)
            .where(
                PrescriptionProcessingJobRow.id == job.id,
                PrescriptionProcessingJobRow.status == "processing",
                PrescriptionProcessingJobRow.attempt_count == job.attempt_count,
            )
            .values(
                status="needs_review",
                completed_at=datetime.now(UTC),
            )
        )
        if getattr(cas_res, "rowcount", 0) != 1:
            db.rollback()
            fresh = db.get(PrescriptionProcessingJobRow, job.id)
            return fresh or job
        db.commit()
        db.refresh(job)
        return job

    except Exception as exc:
        db.rollback()
        err_code, err_msg, retryable = _classify_worker_exception(exc)
        fresh = db.get(PrescriptionProcessingJobRow, job.id)
        if fresh is not None:
            if fresh.status != "processing" or fresh.attempt_count != job.attempt_count:
                return fresh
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


def reclaim_stale_processing_jobs(
    db: Session,
    *,
    stale_seconds: int = 300,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
) -> int:
    """Recover jobs stuck in 'processing' beyond stale_seconds (e.g., after worker crash)."""
    from datetime import timedelta

    cutoff = datetime.now(UTC) - timedelta(seconds=stale_seconds)
    stale_jobs = list(
        db.scalars(
            select(PrescriptionProcessingJobRow).where(
                PrescriptionProcessingJobRow.status == "processing",
                PrescriptionProcessingJobRow.started_at.is_not(None),
                PrescriptionProcessingJobRow.started_at < cutoff,
            )
        ).all()
    )
    reclaimed = 0
    for job in stale_jobs:
        if job.attempt_count < max_attempts:
            job.status = "queued"
            job.error_code = "WORKER_CRASH_RECOVERED"
            job.error_message_sanitized = "Job recovered after interrupted processing."
        else:
            job.status = "failed"
            job.error_code = "DEAD_LETTER_MAX_ATTEMPTS"
            job.error_message_sanitized = "Job exceeded maximum processing attempts."
            job.completed_at = datetime.now(UTC)
        reclaimed += 1
    if reclaimed:
        db.commit()
    return reclaimed


_rx_worker_task: Any = None
_rx_worker_status: dict[str, Any] = {
    "enabled": False,
    "running": False,
    "last_cycle_at": None,
    "last_error_code": None,
    "processed_jobs": 0,
}


def get_prescription_worker_status() -> dict[str, Any]:
    return dict(_rx_worker_status)


def start_prescription_worker() -> None:
    import asyncio
    from app.core.config import get_settings
    from app.db.session import SessionLocal

    settings = get_settings()
    _rx_worker_status["enabled"] = settings.prescription_worker_enabled
    if not settings.prescription_worker_enabled:
        return

    global _rx_worker_task
    if _rx_worker_task is not None and not _rx_worker_task.done():
        return

    async def _loop() -> None:
        _rx_worker_status["running"] = True
        try:
            while True:
                try:
                    def _run_once() -> int:
                        with SessionLocal() as db:
                            reclaim_stale_processing_jobs(db, stale_seconds=settings.prescription_worker_stale_seconds)
                            claimed = claim_next_prescription_job(db)
                            if claimed is None:
                                return 0
                            process_claimed_job(db, claimed)
                            return 1

                    processed = await asyncio.to_thread(_run_once)
                    _rx_worker_status["last_cycle_at"] = datetime.now(UTC).isoformat()
                    _rx_worker_status["last_error_code"] = None
                    _rx_worker_status["processed_jobs"] = int(_rx_worker_status["processed_jobs"]) + processed
                except Exception as exc:
                    _rx_worker_status["last_error_code"] = type(exc).__name__
                await asyncio.sleep(settings.prescription_worker_poll_seconds)
        except asyncio.CancelledError:
            raise
        finally:
            _rx_worker_status["running"] = False

    _rx_worker_task = asyncio.create_task(_loop())


async def stop_prescription_worker() -> None:
    import asyncio

    global _rx_worker_task
    if _rx_worker_task is not None:
        _rx_worker_task.cancel()
        try:
            await _rx_worker_task
        except asyncio.CancelledError:
            pass
        _rx_worker_task = None
