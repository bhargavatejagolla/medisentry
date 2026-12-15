from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..authorization.permissions import AuthorizationContext, bind_rls_context, require_permission
from ..db.models import (
    PatientDocumentRow,
    PrescriptionMedicationDraftRow,
    PrescriptionProcessingJobRow,
)
from ..db.session import get_db
from ..prescriptions.worker import get_prescription_worker_status
from ..services.monitoring_worker import get_worker_status as get_monitoring_worker_status

router = APIRouter(prefix="/observability", tags=["observability"])


@router.get("/metrics")
def get_operational_metrics(
    context: AuthorizationContext = Depends(require_permission("audit.read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Privacy-safe operational metrics for the active organization (zero PII)."""
    bind_rls_context(db, context, "audit.read")
    org_id = str(context.organization_id)

    job_rows = db.execute(
        select(PrescriptionProcessingJobRow.status, func.count(PrescriptionProcessingJobRow.id))
        .where(PrescriptionProcessingJobRow.organization_id == org_id)
        .group_by(PrescriptionProcessingJobRow.status)
    ).all()
    job_counts = {str(status_key): int(cnt) for status_key, cnt in job_rows}
    total_jobs = sum(job_counts.values())
    failed_jobs = job_counts.get("failed", 0)

    draft_rows = db.execute(
        select(PrescriptionMedicationDraftRow.resolution_outcome, func.count(PrescriptionMedicationDraftRow.id))
        .where(PrescriptionMedicationDraftRow.organization_id == org_id)
        .group_by(PrescriptionMedicationDraftRow.resolution_outcome)
    ).all()
    resolution_counts = {str(k or "unmatched"): int(cnt) for k, cnt in draft_rows}
    total_drafts = sum(resolution_counts.values())
    uncertain_drafts = resolution_counts.get("ambiguous", 0) + resolution_counts.get("unmatched", 0)

    active_docs = int(
        db.scalar(
            select(func.count(PatientDocumentRow.id)).where(
                PatientDocumentRow.organization_id == org_id,
                PatientDocumentRow.status == "active",
            )
        )
        or 0
    )

    return {
        "organization_id": org_id,
        "workers": {
            "monitoring": get_monitoring_worker_status(),
            "prescription": get_prescription_worker_status(),
        },
        "documents": {"active_total": active_docs},
        "prescription_jobs": {
            "total": total_jobs,
            "queue_depth": job_counts.get("queued", 0),
            "processing": job_counts.get("processing", 0),
            "needs_review": job_counts.get("needs_review", 0),
            "verified": job_counts.get("verified", 0),
            "rejected": job_counts.get("rejected", 0),
            "failed": failed_jobs,
            "failure_rate": round(failed_jobs / total_jobs, 4) if total_jobs else 0.0,
        },
        "resolution": {
            "total_drafts": total_drafts,
            "by_outcome": resolution_counts,
            "uncertainty_rate": round(uncertain_drafts / total_drafts, 4) if total_drafts else 0.0,
        },
    }
