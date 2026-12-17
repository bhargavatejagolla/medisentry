from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..audit.service import record_event
from ..authorization.patient_access import require_patient_access
from ..authorization.permissions import (
    AuthorizationContext,
    bind_rls_context,
    require_any_permission,
    require_permission,
)
from ..db.models import PrescriptionProcessingJobRow
from ..db.session import get_db
from ..intelligence.prescription_explainer import generate_prescription_explanation
from ..prescriptions.reconciliation.service import (
    list_reconciliation_analyses,
    run_prescription_reconciliation_analysis,
)
from ..prescriptions.review.schemas import (
    CandidateReviewRequest,
    DraftDecisionRequest,
    FieldReviewRequest,
    PrescriptionVerificationRequest,
)
from ..prescriptions.review.service import (
    decide_draft,
    get_review_workspace,
    list_review_history,
    review_draft_candidate,
    review_draft_field,
    submit_prescription_verification,
)
from ..prescriptions.service import (
    enqueue_prescription_job,
    get_prescription_job_detail,
    list_organization_prescription_jobs,
    list_patient_prescription_jobs,
    serialize_job,
)

router = APIRouter(prefix="/patients/{patient_id}", tags=["prescription intelligence"])
queue_router = APIRouter(prefix="/prescription-jobs", tags=["prescription intelligence"])


@queue_router.get("")
def get_organization_prescription_jobs(
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=100),
    context: AuthorizationContext = Depends(require_permission("document.read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    return list_organization_prescription_jobs(db, context, status_filter=status_filter, limit=limit)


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


class ResolvePrescriptionJobRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    catalogue_version_id: str | None = None
    max_candidates: int = Field(default=5, ge=1, le=10)


@router.get("/prescription-jobs/{job_id}/resolutions")
def get_prescription_job_resolutions(
    patient_id: str,
    job_id: str,
    context: AuthorizationContext = Depends(require_permission("document.read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    detail = get_prescription_job_detail(db, context, patient_id, job_id)
    return {
        "job": detail["job"],
        "drafts": [
            {
                "id": d["id"],
                "page_number": d["page_number"],
                "line_index": d["line_index"],
                "raw_line_text": d["raw_line_text"],
                "resolution_outcome": d["resolution_outcome"],
                "resolution_confidence": d["resolution_confidence"],
                "catalogue_version_id": d["catalogue_version_id"],
                "resolved_concept_id": d["resolved_concept_id"],
                "resolved_product_id": d["resolved_product_id"],
                "review_status": d["review_status"],
                "resolution_snapshot": d["candidates"],
            }
            for d in detail["drafts"]
        ],
    }


@router.post("/prescription-jobs/{job_id}/resolve", status_code=status.HTTP_202_ACCEPTED)
def enqueue_prescription_resolution(
    patient_id: str,
    job_id: str,
    request: Request,
    payload: ResolvePrescriptionJobRequest | None = None,
    context: AuthorizationContext = Depends(
        require_any_permission("prescription.reconcile", "prescription.review")
    ),
    db: Session = Depends(get_db),
    x_request_id: str | None = Header(default=None),
) -> dict[str, Any]:
    """Queue asynchronous re-resolution for an extracted job without blocking the HTTP request."""
    effective_perm = (
        "prescription.reconcile"
        if "prescription.reconcile" in context.permissions
        else "prescription.review"
    )
    bind_rls_context(db, context, effective_perm)
    patient = require_patient_access(db, context, patient_id, "write")
    if patient.archived_at is not None:
        raise HTTPException(
            status_code=409,
            detail="Archived patient records are read-only; restore the patient first",
        )
    job = db.scalar(
        select(PrescriptionProcessingJobRow).where(
            PrescriptionProcessingJobRow.id == job_id,
            PrescriptionProcessingJobRow.patient_id == patient_id,
            PrescriptionProcessingJobRow.organization_id == str(context.organization_id),
        )
    )
    if job is None:
        raise HTTPException(status_code=404, detail="Prescription processing job not found")
    if job.status in {"queued", "processing"}:
        raise HTTPException(status_code=409, detail="Prescription job is already queued or processing")

    job.status = "queued"
    job.error_code = None
    job.error_message_sanitized = None
    record_event(
        db,
        action="update",
        target_type="prescription_processing_job",
        target_id=job.id,
        actor_id=str(context.user_id),
        organization_id=str(context.organization_id),
        patient_id=patient_id,
        request_id=x_request_id,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
        details={
            "operation": "enqueue_resolution",
            "catalogue_version_id": payload.catalogue_version_id if payload else None,
        },
    )
    db.commit()
    db.refresh(job)
    return serialize_job(job)


@router.post("/prescription-jobs/{job_id}/reconciliation-analysis", status_code=status.HTTP_201_CREATED)
def create_prescription_reconciliation_analysis(
    patient_id: str,
    job_id: str,
    request: Request,
    context: AuthorizationContext = Depends(require_permission("prescription.reconcile")),
    db: Session = Depends(get_db),
    x_request_id: str | None = Header(default=None),
) -> dict[str, Any]:
    report = run_prescription_reconciliation_analysis(
        db,
        context,
        patient_id,
        job_id,
        request_id=x_request_id,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    return report.model_dump()


@router.get("/prescription-jobs/{job_id}/reconciliation-analysis")
def get_prescription_reconciliation_analyses(
    patient_id: str,
    job_id: str,
    context: AuthorizationContext = Depends(require_permission("prescription.reconcile")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    reports = list_reconciliation_analyses(db, context, patient_id, job_id)
    return [r.model_dump() for r in reports]


@router.get("/prescription-jobs/{job_id}/review")
def get_prescription_review_workspace(
    patient_id: str,
    job_id: str,
    context: AuthorizationContext = Depends(require_permission("prescription.review")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return get_review_workspace(db, context, patient_id, job_id)


@router.get("/prescription-jobs/{job_id}/review/history")
def get_prescription_review_history(
    patient_id: str,
    job_id: str,
    context: AuthorizationContext = Depends(require_permission("prescription.review")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    return list_review_history(db, context, patient_id, job_id)


@router.patch("/prescription-jobs/{job_id}/drafts/{draft_id}/fields/{field_name}")
def patch_prescription_draft_field(
    patient_id: str,
    job_id: str,
    draft_id: str,
    field_name: str,
    payload: FieldReviewRequest,
    context: AuthorizationContext = Depends(require_permission("prescription.review")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return review_draft_field(db, context, patient_id, job_id, draft_id, field_name, payload)


@router.post("/prescription-jobs/{job_id}/drafts/{draft_id}/candidate")
def post_prescription_draft_candidate(
    patient_id: str,
    job_id: str,
    draft_id: str,
    payload: CandidateReviewRequest,
    context: AuthorizationContext = Depends(require_permission("prescription.review")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return review_draft_candidate(db, context, patient_id, job_id, draft_id, payload)


@router.post("/prescription-jobs/{job_id}/drafts/{draft_id}/decision")
def post_prescription_draft_decision(
    patient_id: str,
    job_id: str,
    draft_id: str,
    payload: DraftDecisionRequest,
    context: AuthorizationContext = Depends(require_permission("prescription.review")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return decide_draft(db, context, patient_id, job_id, draft_id, payload)


@router.post("/prescription-jobs/{job_id}/verification")
def post_prescription_verification(
    patient_id: str,
    job_id: str,
    payload: PrescriptionVerificationRequest,
    context: AuthorizationContext = Depends(require_permission("prescription.verify")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return submit_prescription_verification(db, context, patient_id, job_id, payload)


@router.post("/prescription-jobs/{job_id}/request-reupload")
def post_prescription_request_reupload(
    patient_id: str,
    job_id: str,
    payload: PrescriptionVerificationRequest,
    context: AuthorizationContext = Depends(require_permission("prescription.verify")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    reupload_payload = payload.model_copy(update={"decision": "needs_reupload"})
    return submit_prescription_verification(db, context, patient_id, job_id, reupload_payload)


@router.post("/prescription-jobs/{job_id}/ai-explanation")
def post_prescription_ai_explanation(
    patient_id: str,
    job_id: str,
    context: AuthorizationContext = Depends(require_permission("prescription.review")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return generate_prescription_explanation(db, context, patient_id, job_id).model_dump()
