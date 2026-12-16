from __future__ import annotations

import hashlib
import re
from typing import Any
from uuid import uuid4

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..audit.service import record_event
from ..authorization.patient_access import require_patient_access
from ..authorization.permissions import AuthorizationContext, bind_rls_context
from ..core.config import get_settings
from ..db.models import PatientDocumentRow, PrescriptionProcessingJobRow

_ALLOWED_MIME = {"application/pdf", "image/jpeg", "image/png"}
_MAX_FILENAME = 120


def _storage_client() -> Any:
    settings = get_settings()
    if not settings.supabase_url or not settings.supabase_secret_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Private document storage is not configured",
        )
    from supabase import create_client
    return create_client(settings.supabase_url, settings.supabase_secret_key)


def _detect_mime(data: bytes) -> str | None:
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    return None


def _safe_filename(name: str) -> str:
    base = name.replace("\\", "/").split("/")[-1].strip()
    base = re.sub(r"[^A-Za-z0-9._-]", "_", base)[:_MAX_FILENAME]
    if not base or base in {".", ".."}:
        return "clinical-document"
    return base


def _clean_optional_text(value: str | None, max_len: int) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped[:max_len] if stripped else None


def _store_validated_patient_document(
    db: Session,
    *,
    organization_id: str,
    patient_id: str,
    actor_user_id: str,
    file: UploadFile,
    prescriber_name: str | None = None,
    prescriber_specialty: str | None = None,
    facility_name: str | None = None,
    prescription_date: str | None = None,
    request_id: str | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
    auto_commit: bool = True,
) -> PatientDocumentRow:
    settings = get_settings()
    payload = file.file.read(settings.storage_max_upload_bytes + 1)
    if not payload:
        raise HTTPException(status_code=422, detail="Empty files are not accepted")
    if len(payload) > settings.storage_max_upload_bytes:
        raise HTTPException(status_code=413, detail="File exceeds the configured size limit")
    detected = _detect_mime(payload)
    if detected is None or detected not in _ALLOWED_MIME:
        raise HTTPException(
            status_code=415,
            detail="Only valid PDF, JPEG and PNG documents are accepted",
        )
    extension = _safe_filename(file.filename or "").lower().rsplit(".", 1)[-1]
    expected_extensions = {
        "application/pdf": {"pdf"},
        "image/jpeg": {"jpg", "jpeg"},
        "image/png": {"png"},
    }
    if extension not in expected_extensions[detected]:
        raise HTTPException(status_code=415, detail="File extension does not match its actual content")
    if file.content_type and file.content_type not in _ALLOWED_MIME:
        raise HTTPException(status_code=415, detail="Declared content type is not allowed")
    if detected == "application/pdf" and len(payload) > 64:
        import pypdfium2

        try:
            pdf = pypdfium2.PdfDocument(payload)
            page_count = len(pdf)
            pdf.close()
        except Exception as exc:
            raise HTTPException(status_code=422, detail="Malformed or unreadable PDF document") from exc
        if page_count < 1 or page_count > 20:
            raise HTTPException(
                status_code=422,
                detail="PDF page count must be between 1 and 20 pages",
            )

    clean_prescriber = _clean_optional_text(prescriber_name, 200)
    clean_specialty = _clean_optional_text(prescriber_specialty, 120)
    clean_facility = _clean_optional_text(facility_name, 200)
    clean_rx_date = _clean_optional_text(prescription_date, 32)

    document_id = str(uuid4())
    bucket = "patient-documents"
    filename = _safe_filename(file.filename or "clinical-document")
    object_path = f"{organization_id}/{patient_id}/{document_id}_{filename}"
    client = _storage_client()
    try:
        client.storage.from_(bucket).upload(
            object_path,
            payload,
            {"content-type": detected, "upsert": "false", "cache-control": "private, max-age=0"},
        )
        row = PatientDocumentRow(
            id=document_id,
            organization_id=organization_id,
            patient_id=patient_id,
            uploaded_by=actor_user_id,
            bucket_id=bucket,
            object_path=object_path,
            original_filename=filename,
            content_type=detected,
            size_bytes=len(payload),
            sha256_hex=hashlib.sha256(payload).hexdigest(),
            prescriber_name=clean_prescriber,
            prescriber_specialty=clean_specialty,
            facility_name=clean_facility,
            prescription_date=clean_rx_date,
            status="active",
        )
        db.add(row)
        record_event(
            db, action="create", target_type="patient_document", target_id=document_id,
            actor_id=actor_user_id, organization_id=organization_id,
            patient_id=patient_id, request_id=request_id, ip_address=ip_address,
            user_agent=user_agent,
            details={
                "content_type": detected,
                "size_bytes": len(payload),
                "prescriber_name": clean_prescriber,
                "prescriber_specialty": clean_specialty,
                "facility_name": clean_facility,
                "prescription_date": clean_rx_date,
            },
        )
        if auto_commit:
            db.commit()
            db.refresh(row)
        else:
            db.flush()
        return row
    except Exception:
        db.rollback()
        try:
            client.storage.from_(bucket).remove([object_path])
        except Exception:
            # Orphan cleanup is reconciled by the storage maintenance job.
            pass
        raise


def upload_patient_document(
    db: Session,
    context: AuthorizationContext,
    patient_id: str,
    file: UploadFile,
    *,
    prescriber_name: str | None = None,
    prescriber_specialty: str | None = None,
    facility_name: str | None = None,
    prescription_date: str | None = None,
    request_id: str | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> PatientDocumentRow:
    bind_rls_context(db, context, "document.upload")
    patient = require_patient_access(db, context, patient_id, "write")
    if patient.archived_at is not None:
        raise HTTPException(status_code=409, detail="Archived patient records are read-only; restore the patient first")
    return _store_validated_patient_document(
        db,
        organization_id=str(context.organization_id),
        patient_id=patient_id,
        actor_user_id=str(context.user_id),
        file=file,
        prescriber_name=prescriber_name,
        prescriber_specialty=prescriber_specialty,
        facility_name=facility_name,
        prescription_date=prescription_date,
        request_id=request_id,
        ip_address=ip_address,
        user_agent=user_agent,
    )


def upload_linked_patient_document(
    db: Session,
    *,
    organization_id: str,
    patient_id: str,
    actor_user_id: str,
    file: UploadFile,
    prescriber_name: str | None = None,
    prescriber_specialty: str | None = None,
    facility_name: str | None = None,
    prescription_date: str | None = None,
    request_id: str | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> tuple[PatientDocumentRow, PrescriptionProcessingJobRow]:
    row = _store_validated_patient_document(
        db,
        organization_id=organization_id,
        patient_id=patient_id,
        actor_user_id=actor_user_id,
        file=file,
        prescriber_name=prescriber_name,
        prescriber_specialty=prescriber_specialty,
        facility_name=facility_name,
        prescription_date=prescription_date,
        request_id=request_id,
        ip_address=ip_address,
        user_agent=user_agent,
        auto_commit=False,
    )
    job = PrescriptionProcessingJobRow(
        id=str(uuid4()),
        organization_id=organization_id,
        patient_id=patient_id,
        document_id=row.id,
        requested_by=actor_user_id,
        status="queued",
        attempt_count=0,
    )
    db.add(job)
    record_event(
        db,
        action="create",
        target_type="prescription_job",
        target_id=job.id,
        actor_id=actor_user_id,
        organization_id=organization_id,
        patient_id=patient_id,
        request_id=request_id,
        ip_address=ip_address,
        user_agent=user_agent,
        details={"document_id": row.id, "source": "patient_portal"},
    )
    db.commit()
    db.refresh(row)
    db.refresh(job)
    return row, job


def list_patient_documents(
    db: Session, context: AuthorizationContext, patient_id: str,
) -> list[dict[str, str | int | None]]:
    bind_rls_context(db, context, "document.read")
    require_patient_access(db, context, patient_id, "read")
    rows = db.scalars(
        select(PatientDocumentRow)
        .where(
            PatientDocumentRow.patient_id == patient_id,
            PatientDocumentRow.organization_id == str(context.organization_id),
            PatientDocumentRow.status == "active",
        )
        .order_by(PatientDocumentRow.created_at.desc())
    ).all()
    for row in rows:
        record_event(
            db, action="read", target_type="patient_document", target_id=row.id,
            actor_id=str(context.user_id), organization_id=str(context.organization_id),
            patient_id=patient_id, details={"operation": "metadata_list"},
        )
    if rows:
        db.commit()
    return [{
        "id": row.id,
        "filename": row.original_filename,
        "content_type": row.content_type,
        "size_bytes": row.size_bytes,
        "prescriber_name": row.prescriber_name,
        "prescriber_specialty": row.prescriber_specialty,
        "facility_name": row.facility_name,
        "prescription_date": row.prescription_date,
        "created_at": row.created_at.isoformat() if row.created_at else "",
    } for row in rows]


def create_document_download_url(
    db: Session,
    context: AuthorizationContext,
    document_id: str,
    patient_id: str,
    *,
    request_id: str | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> dict[str, str | int]:
    bind_rls_context(db, context, "document.read")
    row = db.scalar(select(PatientDocumentRow).where(
        PatientDocumentRow.id == document_id,
        PatientDocumentRow.patient_id == patient_id,
        PatientDocumentRow.organization_id == str(context.organization_id),
        PatientDocumentRow.status == "active",
    ))
    if row is None:
        raise HTTPException(status_code=404, detail="Document not found")
    require_patient_access(db, context, row.patient_id, "read")
    seconds = get_settings().storage_signed_url_seconds
    result = _storage_client().storage.from_(row.bucket_id).create_signed_url(
        row.object_path, seconds
    )
    signed_url = result.get("signedURL") or result.get("signedUrl")
    if not signed_url:
        raise HTTPException(status_code=502, detail="Storage provider did not return a download URL")
    record_event(
        db, action="read", target_type="patient_document", target_id=row.id,
        actor_id=str(context.user_id), organization_id=str(context.organization_id),
        patient_id=row.patient_id, request_id=request_id, ip_address=ip_address,
        user_agent=user_agent, details={"operation": "signed_download", "expires_in": seconds},
    )
    db.commit()
    return {"signed_url": signed_url, "expires_in": seconds, "filename": row.original_filename}


def create_linked_patient_document_download_url(
    db: Session,
    *,
    patient_id: str,
    organization_id: str,
    document_id: str,
    actor_user_id: str,
    request_id: str | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> dict[str, str | int]:
    """Generate a short-lived signed download URL for a verified linked patient's own document."""
    row = db.scalar(
        select(PatientDocumentRow).where(
            PatientDocumentRow.id == document_id,
            PatientDocumentRow.patient_id == patient_id,
            PatientDocumentRow.organization_id == organization_id,
            PatientDocumentRow.status == "active",
        )
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Document not found")
    seconds = get_settings().storage_signed_url_seconds
    result = _storage_client().storage.from_(row.bucket_id).create_signed_url(
        row.object_path, seconds
    )
    signed_url = result.get("signedURL") or result.get("signedUrl")
    if not signed_url:
        raise HTTPException(status_code=502, detail="Storage provider did not return a download URL")
    record_event(
        db,
        action="read",
        target_type="patient_document",
        target_id=row.id,
        actor_id=actor_user_id,
        organization_id=organization_id,
        patient_id=patient_id,
        request_id=request_id,
        ip_address=ip_address,
        user_agent=user_agent,
        details={"operation": "patient_portal_signed_download", "expires_in": seconds},
    )
    db.commit()
    return {
        "signed_url": signed_url,
        "expires_in": seconds,
        "filename": row.original_filename,
        "content_type": row.content_type,
    }
