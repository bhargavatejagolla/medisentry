from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..authorization.patient_access import patient_access_exists
from ..authorization.permissions import AuthorizationContext, bind_rls_context, require_permission
from ..db.models import (
    AlertRow,
    AssessmentRow,
    PatientDocumentRow,
    PatientMedicationRow,
    PatientRow,
    PrescriptionMedicationDraftRow,
    PrescriptionProcessingJobRow,
    PrescriptionReconciliationRow,
    PrescriptionReviewEventRow,
    ProfileRow,
)
from ..db.session import get_db
from ..prescriptions.service import serialize_job
from ..prescriptions.worker import get_prescription_worker_status

router = APIRouter(prefix="/pharmacy", tags=["pharmacist workspace"])

_OPEN_ALERT_STATUSES = ("open", "under_investigation", "escalated")


@router.get("/summary")
def get_pharmacy_command_center_summary(
    context: AuthorizationContext = Depends(require_permission("prescription.review")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return live persisted operational metrics and recent review activity for the Pharmacist Workspace."""
    bind_rls_context(db, context, "prescription.review")
    org_id = str(context.organization_id)

    accessible_patients = (
        select(PatientRow.id)
        .where(
            PatientRow.organization_id == org_id,
            PatientRow.archived_at.is_(None),
            patient_access_exists(context, PatientRow.id, "read"),
        )
        .subquery()
    )
    patient_ids_sel = select(accessible_patients.c.id)

    # Prescription job counts by status
    job_status_rows = db.execute(
        select(
            PrescriptionProcessingJobRow.status,
            func.count(PrescriptionProcessingJobRow.id),
        )
        .join(PatientDocumentRow, PatientDocumentRow.id == PrescriptionProcessingJobRow.document_id)
        .where(
            PrescriptionProcessingJobRow.organization_id == org_id,
            PrescriptionProcessingJobRow.patient_id.in_(patient_ids_sel),
            PatientDocumentRow.status == "active",
        )
        .group_by(PrescriptionProcessingJobRow.status)
    ).all()
    by_status = {str(st): int(cnt) for st, cnt in job_status_rows}

    unresolved_identities = (
        db.scalar(
            select(func.count(PatientMedicationRow.id)).where(
                PatientMedicationRow.patient_id.in_(patient_ids_sel),
                or_(
                    PatientMedicationRow.resolved_med_id.is_(None),
                    PatientMedicationRow.resolution_ambiguity.is_(True),
                ),
            )
        )
        or 0
    )

    active_safety_alerts = (
        db.scalar(
            select(func.count(AlertRow.id))
            .join(AssessmentRow, AssessmentRow.id == AlertRow.assessment_id)
            .where(
                AssessmentRow.patient_id.in_(patient_ids_sel),
                AlertRow.review_status.in_(_OPEN_ALERT_STATUSES),
            )
        )
        or 0
    )

    assigned_alerts_to_me = (
        db.scalar(
            select(func.count(AlertRow.id))
            .join(AssessmentRow, AssessmentRow.id == AlertRow.assessment_id)
            .where(
                AssessmentRow.patient_id.in_(patient_ids_sel),
                AlertRow.review_status.in_(_OPEN_ALERT_STATUSES),
                AlertRow.assigned_to_user_id == str(context.user_id),
            )
        )
        or 0
    )

    # Recent prescription review activity (persisted review events)
    recent_events = db.execute(
        select(PrescriptionReviewEventRow, PatientRow.display_name, ProfileRow.display_name)
        .join(PatientRow, PatientRow.id == PrescriptionReviewEventRow.patient_id)
        .outerjoin(ProfileRow, ProfileRow.id == PrescriptionReviewEventRow.reviewer_id)
        .where(
            PrescriptionReviewEventRow.organization_id == org_id,
            PrescriptionReviewEventRow.patient_id.in_(patient_ids_sel),
        )
        .order_by(PrescriptionReviewEventRow.created_at.desc())
        .limit(12)
    ).all()

    return {
        "counts": {
            "pending_reviews": by_status.get("needs_review", 0),
            "processing_jobs": by_status.get("queued", 0) + by_status.get("processing", 0),
            "failed_jobs": by_status.get("failed", 0),
            "completed_reviews": (
                by_status.get("verified", 0)
                + by_status.get("applied", 0)
                + by_status.get("rejected", 0)
            ),
            "pending_reconciliations": by_status.get("verified", 0),
            "unresolved_identities": int(unresolved_identities),
            "active_safety_alerts": int(active_safety_alerts),
            "assigned_alerts_to_me": int(assigned_alerts_to_me),
        },
        "recent_review_activity": [
            {
                "id": ev.id,
                "job_id": ev.job_id,
                "patient_id": ev.patient_id,
                "patient_display_name": pat_name,
                "event_type": ev.event_type,
                "field_name": ev.field_name,
                "reviewer_id": ev.reviewer_id,
                "reviewer_name": reviewer_name or "Staff reviewer",
                "reason": ev.reason,
                "created_at": ev.created_at.isoformat() if ev.created_at else None,
            }
            for ev, pat_name, reviewer_name in recent_events
        ],
        "worker_status": get_prescription_worker_status(),
    }


@router.get("/prescription-queue")
def get_pharmacy_prescription_queue(
    status_filter: str | None = Query(default=None, alias="status"),
    q: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    context: AuthorizationContext = Depends(require_permission("prescription.review")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return a paginated, searchable, filterable prescription review queue."""
    bind_rls_context(db, context, "prescription.review")
    org_id = str(context.organization_id)

    base_filters = [
        PrescriptionProcessingJobRow.organization_id == org_id,
        PatientRow.archived_at.is_(None),
        PatientDocumentRow.status == "active",
        patient_access_exists(context, PatientRow.id, "read"),
    ]

    if status_filter == "active":
        base_filters.append(
            PrescriptionProcessingJobRow.status.in_(("needs_review", "queued", "processing", "failed"))
        )
    elif status_filter:
        base_filters.append(PrescriptionProcessingJobRow.status == status_filter)

    if q and q.strip():
        like_term = f"%{q.strip()}%"
        base_filters.append(
            or_(
                PatientRow.display_name.ilike(like_term),
                PatientDocumentRow.original_filename.ilike(like_term),
                PatientDocumentRow.prescriber_name.ilike(like_term),
                PatientDocumentRow.facility_name.ilike(like_term),
            )
        )

    total = (
        db.scalar(
            select(func.count(PrescriptionProcessingJobRow.id))
            .join(PatientRow, PatientRow.id == PrescriptionProcessingJobRow.patient_id)
            .join(PatientDocumentRow, PatientDocumentRow.id == PrescriptionProcessingJobRow.document_id)
            .where(*base_filters)
        )
        or 0
    )

    rows = db.execute(
        select(PrescriptionProcessingJobRow, PatientRow, PatientDocumentRow)
        .join(PatientRow, PatientRow.id == PrescriptionProcessingJobRow.patient_id)
        .join(PatientDocumentRow, PatientDocumentRow.id == PrescriptionProcessingJobRow.document_id)
        .where(*base_filters)
        .order_by(PrescriptionProcessingJobRow.created_at.desc())
        .offset(offset)
        .limit(limit)
    ).all()

    job_ids = [job.id for job, _, _ in rows]
    draft_stats: dict[str, dict[str, int]] = {}
    applied_job_ids: set[str] = set()
    latest_reviewer_by_job: dict[str, str] = {}

    if job_ids:
        draft_rows = db.execute(
            select(
                PrescriptionMedicationDraftRow.job_id,
                PrescriptionMedicationDraftRow.review_status,
                PrescriptionMedicationDraftRow.resolution_outcome,
            ).where(PrescriptionMedicationDraftRow.job_id.in_(job_ids))
        ).all()
        for jid, r_status, res_outcome in draft_rows:
            st = draft_stats.setdefault(
                jid, {"total": 0, "pending": 0, "unresolved": 0}
            )
            st["total"] += 1
            if r_status == "pending":
                st["pending"] += 1
            if res_outcome in ("unmatched", "ambiguous", "candidate", None):
                st["unresolved"] += 1

        applied_job_ids = set(
            db.scalars(
                select(PrescriptionReconciliationRow.job_id).where(
                    PrescriptionReconciliationRow.job_id.in_(job_ids)
                )
            ).all()
        )

        ev_rows = db.execute(
            select(PrescriptionReviewEventRow.job_id, ProfileRow.display_name)
            .outerjoin(ProfileRow, ProfileRow.id == PrescriptionReviewEventRow.reviewer_id)
            .where(PrescriptionReviewEventRow.job_id.in_(job_ids))
            .order_by(PrescriptionReviewEventRow.created_at.desc())
        ).all()
        for jid, rev_name in ev_rows:
            if jid not in latest_reviewer_by_job and rev_name:
                latest_reviewer_by_job[jid] = rev_name

    items: list[dict[str, Any]] = []
    for job, pat, doc in rows:
        payload = serialize_job(job)
        st = draft_stats.get(job.id, {"total": 0, "pending": 0, "unresolved": 0})
        payload.update(
            {
                "patient_display_name": pat.display_name,
                "filename": doc.original_filename,
                "prescriber_name": doc.prescriber_name,
                "prescriber_specialty": doc.prescriber_specialty,
                "facility_name": doc.facility_name,
                "prescription_date": doc.prescription_date,
                "draft_count": st["total"],
                "pending_draft_count": st["pending"],
                "unresolved_draft_count": st["unresolved"],
                "latest_reviewer_name": latest_reviewer_by_job.get(job.id),
                "reconciliation_applied": job.id in applied_job_ids,
            }
        )
        items.append(payload)

    return {
        "total": int(total),
        "limit": limit,
        "offset": offset,
        "items": items,
    }


@router.get("/unresolved-identities")
def list_unresolved_medication_identities(
    limit: int = Query(default=25, ge=1, le=100),
    context: AuthorizationContext = Depends(require_permission("prescription.review")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """List authorized patient medications with unresolved or ambiguous canonical identities."""
    bind_rls_context(db, context, "prescription.review")
    org_id = str(context.organization_id)
    rows = db.execute(
        select(PatientMedicationRow, PatientRow.display_name)
        .join(PatientRow, PatientRow.id == PatientMedicationRow.patient_id)
        .where(
            PatientRow.organization_id == org_id,
            PatientRow.archived_at.is_(None),
            patient_access_exists(context, PatientRow.id, "read"),
            or_(
                PatientMedicationRow.resolved_med_id.is_(None),
                PatientMedicationRow.resolution_ambiguity.is_(True),
            ),
        )
        .order_by(PatientMedicationRow.updated_at.desc())
        .limit(limit)
    ).all()

    return [
        {
            "id": med.id,
            "patient_id": med.patient_id,
            "patient_display_name": pat_name,
            "original_name": med.original_name,
            "normalized_name": med.normalized_name,
            "strength": med.strength,
            "dose": med.dose,
            "resolution_status": med.resolution_status,
            "resolution_ambiguity": med.resolution_ambiguity,
            "verification_status": med.verification_status,
            "source": med.source,
        }
        for med, pat_name in rows
    ]
