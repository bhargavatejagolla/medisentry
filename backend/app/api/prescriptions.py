from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Header, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from ..authorization.permissions import AuthorizationContext, require_permission
from ..db.session import get_db
from ..prescriptions.service import (
    enqueue_prescription_job,
    get_prescription_job_detail,
    list_patient_prescription_jobs,
    serialize_job,
)

router = APIRouter(prefix="/patients/{patient_id}", tags=["prescription intelligence"])


class EnqueuePrescriptionJobRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=128)


@router.post("/documents/{document_id}/prescription-jobs", status_code=status.HTTP_201_CREATED)
def create_prescription_job(
    patient_id: str,
    document_id: str,
    request: Request,
    payload: EnqueuePrescriptionJobRequest | None = None,
    context: AuthorizationContext = Depends(require_permission("document.upload")),
    db: Session = Depends(get_db),
    x_request_id: str | None = Header(default=None),
) -> dict[str, Any]:
    row = enqueue_prescription_job(
        db,
        context,
        patient_id,
        document_id,
        idempotency_key=payload.idempotency_key if payload else None,
        request_id=x_request_id,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    return serialize_job(row)


@router.get("/prescription-jobs")
def get_prescription_jobs(
    patient_id: str,
    document_id: str | None = Query(default=None),
    context: AuthorizationContext = Depends(require_permission("document.read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    return list_patient_prescription_jobs(db, context, patient_id, document_id=document_id)


@router.get("/prescription-jobs/{job_id}")
def get_prescription_job(
    patient_id: str,
    job_id: str,
    context: AuthorizationContext = Depends(require_permission("document.read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return get_prescription_job_detail(db, context, patient_id, job_id)


@router.get("/prescription-jobs/{job_id}/extractions")
def get_prescription_job_extractions(
    patient_id: str,
    job_id: str,
    version: int | None = Query(default=None, ge=1),
    context: AuthorizationContext = Depends(require_permission("document.read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    detail = get_prescription_job_detail(db, context, patient_id, job_id)
    extractions = detail["extractions"]
    if version is not None:
        extractions = [e for e in extractions if e["extraction_version"] == version]
    ext_ids = {e["id"] for e in extractions}
    drafts = [d for d in detail["drafts"] if d["extraction_id"] in ext_ids]
    return {
        "job": detail["job"],
        "pages": detail["pages"],
        "extractions": extractions,
        "drafts": drafts,
    }
