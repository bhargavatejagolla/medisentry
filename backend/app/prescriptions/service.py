from __future__ import annotations

import hashlib
import json
from typing import Any
from uuid import uuid4

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..audit.service import record_event
from ..authorization.patient_access import patient_access_exists, require_patient_access
from ..authorization.permissions import AuthorizationContext, bind_rls_context
from ..core.config import get_settings
from ..db.models import (
    PatientDocumentRow,
    PatientRow,
    PrescriptionExtractionRow,
    PrescriptionMedicationDraftRow,
    PrescriptionPageRow,
    PrescriptionProcessingJobRow,
    PrescriptionReconciliationRow,
    PrescriptionVerificationRow,
)


def _storage_client() -> Any:
    settings = get_settings()
    if not settings.supabase_url or not settings.supabase_secret_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Private document storage is not configured",
        )
    from supabase import create_client

    return create_client(settings.supabase_url, settings.supabase_secret_key)


def download_document_bytes_verified(document: PatientDocumentRow) -> bytes:
    """Download private document bytes from storage and verify SHA-256 integrity."""
    client = _storage_client()
    payload = client.storage.from_(document.bucket_id).download(document.object_path)
    if not isinstance(payload, (bytes, bytearray)):
        raise RuntimeError("Storage provider returned unexpected payload type")
    raw = bytes(payload)
    digest = hashlib.sha256(raw).hexdigest()
    if digest != document.sha256_hex:
        raise ValueError("Document integrity check failed: SHA-256 mismatch")
    return raw


def enqueue_prescription_job(
    db: Session,
    context: AuthorizationContext,
    patient_id: str,
    document_id: str,
    *,
    idempotency_key: str | None = None,
    request_id: str | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> PrescriptionProcessingJobRow:
    bind_rls_context(db, context, "document.upload")
    patient = require_patient_access(db, context, patient_id, "write")
    if patient.archived_at is not None:
        raise HTTPException(
            status_code=409,
            detail="Archived patient records are read-only; restore the patient first",
        )

    document = db.scalar(
        select(PatientDocumentRow).where(
            PatientDocumentRow.id == document_id,
            PatientDocumentRow.patient_id == patient_id,
            PatientDocumentRow.organization_id == str(context.organization_id),
            PatientDocumentRow.status == "active",
        )
    )
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")

    clean_key = idempotency_key.strip() if idempotency_key else None
    if clean_key:
        existing_keyed = db.scalar(
            select(PrescriptionProcessingJobRow).where(
                PrescriptionProcessingJobRow.organization_id == str(context.organization_id),
                PrescriptionProcessingJobRow.document_id == document_id,
                PrescriptionProcessingJobRow.idempotency_key == clean_key,
            )
        )
        if existing_keyed is not None:
            return existing_keyed

    active_job = db.scalar(
        select(PrescriptionProcessingJobRow).where(
            PrescriptionProcessingJobRow.document_id == document_id,
            PrescriptionProcessingJobRow.status.in_(("queued", "processing")),
        )
    )
    if active_job is not None:
        raise HTTPException(
            status_code=409,
            detail="A prescription processing job is already queued or running for this document",
        )

    job = PrescriptionProcessingJobRow(
        id=str(uuid4()),
        organization_id=str(context.organization_id),
        patient_id=patient_id,
        document_id=document_id,
        requested_by=str(context.user_id),
        status="queued",
        attempt_count=0,
        idempotency_key=clean_key,
    )
    db.add(job)
    record_event(
        db,
        action="create",
        target_type="prescription_processing_job",
        target_id=job.id,
        actor_id=str(context.user_id),
        organization_id=str(context.organization_id),
        patient_id=patient_id,
        request_id=request_id,
        ip_address=ip_address,
        user_agent=user_agent,
        details={"document_id": document_id, "status": "queued"},
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if clean_key:
            existing_keyed = db.scalar(
                select(PrescriptionProcessingJobRow).where(
                    PrescriptionProcessingJobRow.organization_id == str(context.organization_id),
                    PrescriptionProcessingJobRow.document_id == document_id,
                    PrescriptionProcessingJobRow.idempotency_key == clean_key,
                )
            )
            if existing_keyed is not None:
                return existing_keyed
        raise HTTPException(
            status_code=409,
            detail="A prescription processing job is already queued or running for this document",
        ) from exc
    db.refresh(job)
    return job


def serialize_job(row: PrescriptionProcessingJobRow) -> dict[str, Any]:
    return {
        "id": row.id,
        "organization_id": row.organization_id,
        "patient_id": row.patient_id,
        "document_id": row.document_id,
        "requested_by": row.requested_by,
        "status": row.status,
        "engine_name": row.engine_name,
        "engine_version": row.engine_version,
        "attempt_count": row.attempt_count,
        "error_code": row.error_code,
        "error_message_sanitized": row.error_message_sanitized,
        "started_at": row.started_at.isoformat() if row.started_at else None,
        "completed_at": row.completed_at.isoformat() if row.completed_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def list_patient_prescription_jobs(
    db: Session,
    context: AuthorizationContext,
    patient_id: str,
    *,
    document_id: str | None = None,
) -> list[dict[str, Any]]:
    bind_rls_context(db, context, "document.read")
    require_patient_access(db, context, patient_id, "read")
    stmt = select(PrescriptionProcessingJobRow).where(
        PrescriptionProcessingJobRow.patient_id == patient_id,
        PrescriptionProcessingJobRow.organization_id == str(context.organization_id),
    )
    if document_id is not None:
        stmt = stmt.where(PrescriptionProcessingJobRow.document_id == document_id)
    rows = db.scalars(stmt.order_by(PrescriptionProcessingJobRow.created_at.desc())).all()
    return [serialize_job(row) for row in rows]


def list_organization_prescription_jobs(
    db: Session,
    context: AuthorizationContext,
    *,
    status_filter: str | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    bind_rls_context(db, context, "document.read")
    stmt = (
        select(PrescriptionProcessingJobRow, PatientRow, PatientDocumentRow)
        .join(PatientRow, PatientRow.id == PrescriptionProcessingJobRow.patient_id)
        .join(PatientDocumentRow, PatientDocumentRow.id == PrescriptionProcessingJobRow.document_id)
        .where(
            PrescriptionProcessingJobRow.organization_id == str(context.organization_id),
            PatientRow.archived_at.is_(None),
            PatientDocumentRow.status == "active",
            patient_access_exists(context, PatientRow.id, "read"),
        )
        .order_by(PrescriptionProcessingJobRow.created_at.desc())
        .limit(max(1, min(limit, 100)))
    )
    if status_filter:
        stmt = stmt.where(PrescriptionProcessingJobRow.status == status_filter)
    rows = db.execute(stmt).all()
    items: list[dict[str, Any]] = []
    for job, pat, doc in rows:
        payload = serialize_job(job)
        payload["patient_display_name"] = pat.display_name
        payload["filename"] = doc.original_filename
        payload["prescriber_name"] = doc.prescriber_name
        payload["prescriber_specialty"] = doc.prescriber_specialty
        payload["facility_name"] = doc.facility_name
        payload["prescription_date"] = doc.prescription_date
        items.append(payload)
    return items


def _safe_json_loads(raw: str | None) -> Any:
    if not raw:
        return None
    try:
        return json.loads(raw)
    except ValueError:
        return None


def get_prescription_job_detail(
    db: Session,
    context: AuthorizationContext,
    patient_id: str,
    job_id: str,
) -> dict[str, Any]:
    bind_rls_context(db, context, "document.read")
    require_patient_access(db, context, patient_id, "read")
    job = db.scalar(
        select(PrescriptionProcessingJobRow).where(
            PrescriptionProcessingJobRow.id == job_id,
            PrescriptionProcessingJobRow.patient_id == patient_id,
            PrescriptionProcessingJobRow.organization_id == str(context.organization_id),
        )
    )
    if job is None:
        raise HTTPException(status_code=404, detail="Prescription processing job not found")

    pages = db.scalars(
        select(PrescriptionPageRow)
        .where(PrescriptionPageRow.job_id == job_id)
        .order_by(PrescriptionPageRow.page_number.asc())
    ).all()
    extractions = db.scalars(
        select(PrescriptionExtractionRow)
        .where(PrescriptionExtractionRow.job_id == job_id)
        .order_by(PrescriptionExtractionRow.created_at.asc())
    ).all()
    drafts = db.scalars(
        select(PrescriptionMedicationDraftRow)
        .where(PrescriptionMedicationDraftRow.job_id == job_id)
        .order_by(
            PrescriptionMedicationDraftRow.page_number.asc(),
            PrescriptionMedicationDraftRow.line_index.asc(),
        )
    ).all()
    verifications = db.scalars(
        select(PrescriptionVerificationRow)
        .where(PrescriptionVerificationRow.job_id == job_id)
        .order_by(PrescriptionVerificationRow.verified_at.desc())
    ).all()
    reconciliation = db.scalar(
        select(PrescriptionReconciliationRow).where(PrescriptionReconciliationRow.job_id == job_id)
    )

    return {
        "job": serialize_job(job),
        "pages": [
            {
                "id": p.id,
                "page_number": p.page_number,
                "width_px": p.width_px,
                "height_px": p.height_px,
                "dpi": p.dpi,
                "rotation_deg": p.rotation_deg,
                "preprocess_profile": p.preprocess_profile,
                "page_ocr_confidence": p.page_ocr_confidence,
            }
            for p in pages
        ],
        "extractions": [
            {
                "id": e.id,
                "page_id": e.page_id,
                "extraction_version": e.extraction_version,
                "extractor_type": e.extractor_type,
                "header": _safe_json_loads(e.header_json),
                "layout": _safe_json_loads(e.layout_json),
                "overall_ocr_confidence": e.overall_ocr_confidence,
                "created_at": e.created_at.isoformat() if e.created_at else None,
            }
            for e in extractions
        ],
        "drafts": [
            {
                "id": d.id,
                "extraction_id": d.extraction_id,
                "page_number": d.page_number,
                "line_index": d.line_index,
                "raw_line_text": d.raw_line_text,
                "medication_name": d.medication_name,
                "strength": d.strength,
                "dosage_form": d.dosage_form,
                "route": d.route,
                "dose": d.dose,
                "frequency": d.frequency,
                "duration": d.duration,
                "instructions": d.instructions,
                "bbox": _safe_json_loads(d.bbox_json),
                "ocr_confidence": d.ocr_confidence,
                "extraction_confidence": d.extraction_confidence,
                "resolution_confidence": d.resolution_confidence,
                "catalogue_version_id": d.catalogue_version_id,
                "resolution_outcome": d.resolution_outcome,
                "resolved_concept_id": d.resolved_concept_id,
                "resolved_product_id": d.resolved_product_id,
                "candidates": _safe_json_loads(d.candidates_json) or [],
                "review_status": d.review_status,
                "final_medication_name": d.final_medication_name,
                "final_strength": d.final_strength,
                "final_dosage_form": d.final_dosage_form,
                "final_route": d.final_route,
                "final_dose": d.final_dose,
                "final_frequency": d.final_frequency,
                "final_duration": d.final_duration,
                "final_instructions": d.final_instructions,
                "reviewed_by": d.reviewed_by,
                "reviewed_at": d.reviewed_at.isoformat() if d.reviewed_at else None,
            }
            for d in drafts
        ],
        "verifications": [
            {
                "id": v.id,
                "verified_by": v.verified_by,
                "decision": v.decision,
                "patient_identity_confirmed": v.patient_identity_confirmed,
                "notes": v.notes,
                "verified_at": v.verified_at.isoformat() if v.verified_at else None,
            }
            for v in verifications
        ],
        "reconciliation": (
            {
                "id": reconciliation.id,
                "verification_id": reconciliation.verification_id,
                "reconciliation_session_id": reconciliation.reconciliation_session_id,
                "reassessment_request_id": reconciliation.reassessment_request_id,
                "applied_by": reconciliation.applied_by,
                "applied_at": reconciliation.applied_at.isoformat() if reconciliation.applied_at else None,
            }
            if reconciliation is not None
            else None
        ),
    }
