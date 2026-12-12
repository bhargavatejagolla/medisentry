from __future__ import annotations

from fastapi import APIRouter, Depends, File, Header, Request, UploadFile, status
from sqlalchemy.orm import Session

from ..authorization.permissions import AuthorizationContext, require_permission
from ..db.session import get_db
from ..storage.service import create_document_download_url, list_patient_documents, upload_patient_document

router = APIRouter(prefix="/patients/{patient_id}/documents", tags=["patient documents"])


@router.post("", status_code=status.HTTP_201_CREATED)
def upload_document(
    patient_id: str,
    request: Request,
    file: UploadFile = File(...),
    context: AuthorizationContext = Depends(require_permission("document.upload")),
    db: Session = Depends(get_db),
    x_request_id: str | None = Header(default=None),
) -> dict[str, object]:
    row = upload_patient_document(
        db, context, patient_id, file, request_id=x_request_id,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    return {
        "id": row.id, "patient_id": row.patient_id, "filename": row.original_filename,
        "content_type": row.content_type, "size_bytes": row.size_bytes,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


@router.get("")
def get_patient_documents(
    patient_id: str,
    context: AuthorizationContext = Depends(require_permission("document.read")),
    db: Session = Depends(get_db),
) -> list[dict[str, str | int]]:
    return list_patient_documents(db, context, patient_id)


@router.get("/{document_id}/download")
def download_document(
    patient_id: str,
    document_id: str,
    request: Request,
    context: AuthorizationContext = Depends(require_permission("document.read")),
    db: Session = Depends(get_db),
    x_request_id: str | None = Header(default=None),
) -> dict[str, str | int]:
    result = create_document_download_url(
        db, context, document_id, patient_id, request_id=x_request_id,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    return result
