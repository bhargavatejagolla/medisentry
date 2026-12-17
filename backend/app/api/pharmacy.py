from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from ..authorization.patient_access import patient_access_exists, require_patient_access
from ..authorization.permissions import (
    AuthorizationContext,
    bind_rls_context,
    require_any_permission,
)
from ..db.models import (
    AlertRow,
    AssessmentRow,
    AuditEventRow,
    ClinicalEscalationRow,
    ClinicalObservationRow,
    MedicationChangeRow,
    MedicationReconciliationSessionRow,
    PatientAllergyRow,
    PatientConditionRow,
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
_RX_PERMS = ("prescription.review", "prescription.verify", "prescription.reconcile")
_IDENTITY_PERMS = ("prescription.review", "prescription.reconcile")
_ALERT_PERMS = ("alert.read", "alert.review")


def _actionable_identity_filter() -> ColumnElement[bool]:
    """Return SQLAlchemy predicate for unresolved/ambiguous medications that still require action."""
    return and_(
        PatientMedicationRow.verified.is_(False),
        PatientMedicationRow.verification_status.notin_(("verified", "rejected")),
        PatientMedicationRow.status != "discontinued",
        or_(
            PatientMedicationRow.resolved_med_id.is_(None),
            PatientMedicationRow.resolution_ambiguity.is_(True),
            PatientMedicationRow.resolution_status.in_(("unmatched", "candidate", "ambiguous")),
        ),
    )


def _matched_perm(context: AuthorizationContext, candidates: tuple[str, ...]) -> str:
    for perm in candidates:
        if perm in context.permissions:
            return perm
    return candidates[0]


@router.get("/summary")
def get_pharmacy_command_center_summary(
    context: AuthorizationContext = Depends(
        require_any_permission(
            "prescription.review",
            "prescription.verify",
            "prescription.reconcile",
            "alert.review",
        )
    ),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return capability-scoped persisted operational metrics for the Pharmacist Workspace."""
    bind_rls_context(
        db,
        context,
        _matched_perm(context, (*_RX_PERMS, "alert.review")),
    )
    org_id = str(context.organization_id)
    perms = context.permissions

    can_rx = any(p in perms for p in _RX_PERMS)
    can_identity = any(p in perms for p in _IDENTITY_PERMS)
    can_alerts = any(p in perms for p in _ALERT_PERMS)
    can_patients = "patient.read" in perms
    can_review_history = "prescription.review" in perms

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

    pending_reviews: int | None = None
    processing_jobs: int | None = None
    failed_jobs: int | None = None
    completed_reviews: int | None = None
    pending_reconciliations: int | None = None

    if can_rx:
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

        pending_reviews = by_status.get("needs_review", 0)
        processing_jobs = by_status.get("queued", 0) + by_status.get("processing", 0)
        failed_jobs = by_status.get("failed", 0)
        completed_reviews = (
            by_status.get("verified", 0)
            + by_status.get("applied", 0)
            + by_status.get("rejected", 0)
        )
        pending_reconciliations = int(
            db.scalar(
                select(func.count(PrescriptionProcessingJobRow.id))
                .join(
                    PatientDocumentRow,
                    PatientDocumentRow.id == PrescriptionProcessingJobRow.document_id,
                )
                .where(
                    PrescriptionProcessingJobRow.organization_id == org_id,
                    PrescriptionProcessingJobRow.patient_id.in_(patient_ids_sel),
                    PatientDocumentRow.status == "active",
                    PrescriptionProcessingJobRow.status == "verified",
                    ~exists(
                        select(PrescriptionReconciliationRow.id).where(
                            PrescriptionReconciliationRow.job_id == PrescriptionProcessingJobRow.id
                        )
                    ),
                )
            )
            or 0
        )

    unresolved_identities: int | None = None
    if can_identity:
        unresolved_identities = int(
            db.scalar(
                select(func.count(PatientMedicationRow.id)).where(
                    PatientMedicationRow.patient_id.in_(patient_ids_sel),
                    _actionable_identity_filter(),
                )
            )
            or 0
        )

    active_safety_alerts: int | None = None
    assigned_alerts_to_me: int | None = None
    if can_alerts:
        active_safety_alerts = int(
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
        assigned_alerts_to_me = int(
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

    authorized_patients_total: int | None = None
    if can_patients:
        authorized_patients_total = int(
            db.scalar(select(func.count()).select_from(accessible_patients)) or 0
        )

    recent_activity: list[dict[str, Any]] | None = None
    if can_review_history:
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
        recent_activity = [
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
        ]

    return {
        "counts": {
            "pending_reviews": pending_reviews,
            "processing_jobs": processing_jobs,
            "failed_jobs": failed_jobs,
            "completed_reviews": completed_reviews,
            "pending_reconciliations": pending_reconciliations,
            "unresolved_identities": unresolved_identities,
            "active_safety_alerts": active_safety_alerts,
            "assigned_alerts_to_me": assigned_alerts_to_me,
            "authorized_patients_total": authorized_patients_total,
        },
        "recent_review_activity": recent_activity,
        "worker_status": get_prescription_worker_status() if can_rx else None,
    }


@router.get("/prescription-queue")
def get_pharmacy_prescription_queue(
    status_filter: str | None = Query(default=None, alias="status"),
    q: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    context: AuthorizationContext = Depends(require_any_permission(*_RX_PERMS)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return a paginated, searchable, filterable prescription review queue."""
    bind_rls_context(db, context, _matched_perm(context, _RX_PERMS))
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
            st = draft_stats.setdefault(jid, {"total": 0, "pending": 0, "unresolved": 0})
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
    context: AuthorizationContext = Depends(require_any_permission(*_IDENTITY_PERMS)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """List actionable unverified/unresolved/ambiguous patient medications with total count."""
    bind_rls_context(db, context, _matched_perm(context, _IDENTITY_PERMS))
    org_id = str(context.organization_id)

    base_filters = [
        PatientRow.organization_id == org_id,
        PatientRow.archived_at.is_(None),
        patient_access_exists(context, PatientRow.id, "read"),
        _actionable_identity_filter(),
    ]

    total = int(
        db.scalar(
            select(func.count(PatientMedicationRow.id))
            .join(PatientRow, PatientRow.id == PatientMedicationRow.patient_id)
            .where(*base_filters)
        )
        or 0
    )

    rows = db.execute(
        select(PatientMedicationRow, PatientRow.display_name)
        .join(PatientRow, PatientRow.id == PatientMedicationRow.patient_id)
        .where(*base_filters)
        .order_by(PatientMedicationRow.updated_at.desc())
        .limit(limit)
    ).all()

    return {
        "total": total,
        "limit": limit,
        "items": [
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
                "verified": med.verified,
                "source": med.source,
            }
            for med, pat_name in rows
        ],
    }


@router.get("/escalations")
def list_pharmacy_escalations(
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=25, ge=1, le=100),
    context: AuthorizationContext = Depends(require_any_permission(*_ALERT_PERMS)),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """List persisted clinical escalations for authorized patients in the active organization."""
    bind_rls_context(db, context, _matched_perm(context, _ALERT_PERMS))
    org_id = str(context.organization_id)
    stmt = (
        select(ClinicalEscalationRow, PatientRow.display_name, AlertRow)
        .join(PatientRow, PatientRow.id == ClinicalEscalationRow.patient_id)
        .join(AlertRow, AlertRow.id == ClinicalEscalationRow.alert_id)
        .where(
            ClinicalEscalationRow.organization_id == org_id,
            PatientRow.archived_at.is_(None),
            patient_access_exists(context, PatientRow.id, "read"),
        )
        .order_by(ClinicalEscalationRow.created_at.desc())
        .limit(limit)
    )
    if status_filter == "active":
        stmt = stmt.where(ClinicalEscalationRow.status.in_(("open", "acknowledged")))
    elif status_filter == "completed":
        stmt = stmt.where(ClinicalEscalationRow.status.in_(("responded", "closed")))
    elif status_filter:
        stmt = stmt.where(ClinicalEscalationRow.status == status_filter)
    rows = db.execute(stmt).all()
    user_ids = {
        uid
        for esc, _, _ in rows
        for uid in (esc.escalated_by_user_id, esc.assigned_clinician_user_id, esc.responded_by_user_id)
        if uid
    }
    names = (
        {
            p.id: p.display_name or p.email
            for p in db.scalars(select(ProfileRow).where(ProfileRow.id.in_(user_ids))).all()
        }
        if user_ids
        else {}
    )
    return [
        {
            "id": esc.id,
            "patient_id": esc.patient_id,
            "patient_display_name": pat_name,
            "alert_id": esc.alert_id,
            "alert_title": alert.title,
            "alert_severity": alert.severity,
            "alert_review_status": alert.review_status,
            "escalated_by_user_id": esc.escalated_by_user_id,
            "escalated_by_name": names.get(esc.escalated_by_user_id, "Pharmacist"),
            "assigned_clinician_user_id": esc.assigned_clinician_user_id,
            "assigned_clinician_name": (
                names.get(esc.assigned_clinician_user_id) if esc.assigned_clinician_user_id else None
            ),
            "reason": esc.reason,
            "clinical_summary": esc.clinical_summary,
            "status": esc.status,
            "clinician_response": esc.clinician_response,
            "responded_by_name": names.get(esc.responded_by_user_id) if esc.responded_by_user_id else None,
            "responded_at": esc.responded_at.isoformat() if esc.responded_at else None,
            "closed_at": esc.closed_at.isoformat() if esc.closed_at else None,
            "created_at": esc.created_at.isoformat() if esc.created_at else None,
        }
        for esc, pat_name, alert in rows
    ]


@router.get("/patients/{patient_id}/context")
def get_pharmacist_patient_context(
    patient_id: str,
    context: AuthorizationContext = Depends(require_any_permission("patient.read", "prescription.review")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return permission-scoped clinical context, provenance, and review history for an authorized patient."""
    perm = "patient.read" if "patient.read" in context.permissions else "prescription.review"
    bind_rls_context(db, context, perm)
    pat = require_patient_access(db, context, patient_id, "read")
    if pat.archived_at is not None:
        raise HTTPException(status_code=404, detail="Patient record is archived")

    perms = context.permissions
    meds = db.scalars(
        select(PatientMedicationRow)
        .where(PatientMedicationRow.patient_id == patient_id)
        .order_by(PatientMedicationRow.created_at.desc())
    ).all()
    verified_meds = [m for m in meds if m.verified is True and m.verification_status == "verified"]
    unconfirmed_meds = [
        m for m in meds
        if not (m.verified is True and m.verification_status == "verified")
        and m.verification_status != "rejected"
    ]

    med_ids = [m.id for m in meds]
    med_changes = (
        db.scalars(
            select(MedicationChangeRow)
            .where(MedicationChangeRow.patient_medication_id.in_(med_ids))
            .order_by(MedicationChangeRow.recorded_at.desc())
            .limit(40)
        ).all()
        if med_ids
        else []
    )

    allergies = db.scalars(
        select(PatientAllergyRow)
        .where(PatientAllergyRow.patient_id == patient_id)
        .order_by(PatientAllergyRow.recorded_at.desc())
    ).all()
    conditions = db.scalars(
        select(PatientConditionRow)
        .where(PatientConditionRow.patient_id == patient_id)
        .order_by(PatientConditionRow.recorded_at.desc())
    ).all()
    observations = db.scalars(
        select(ClinicalObservationRow)
        .where(ClinicalObservationRow.patient_id == patient_id)
        .order_by(ClinicalObservationRow.observed_at.desc())
        .limit(30)
    ).all()

    documents: list[dict[str, Any]] | None = None
    if "document.read" in perms:
        docs = db.scalars(
            select(PatientDocumentRow)
            .where(
                PatientDocumentRow.patient_id == patient_id,
                PatientDocumentRow.organization_id == str(context.organization_id),
                PatientDocumentRow.status == "active",
            )
            .order_by(PatientDocumentRow.created_at.desc())
        ).all()
        jobs = db.scalars(
            select(PrescriptionProcessingJobRow)
            .where(PrescriptionProcessingJobRow.patient_id == patient_id)
            .order_by(PrescriptionProcessingJobRow.created_at.desc())
        ).all()
        job_by_doc = {j.document_id: j for j in jobs}
        documents = [
            {
                "id": d.id,
                "filename": d.original_filename,
                "prescriber_name": d.prescriber_name,
                "facility_name": d.facility_name,
                "prescription_date": d.prescription_date,
                "created_at": d.created_at.isoformat() if d.created_at else None,
                "job_id": job_by_doc[d.id].id if d.id in job_by_doc else None,
                "job_status": job_by_doc[d.id].status if d.id in job_by_doc else None,
            }
            for d in docs
        ]

    assessments: list[dict[str, Any]] | None = None
    if "assessment.read" in perms:
        assm_rows = db.scalars(
            select(AssessmentRow)
            .where(AssessmentRow.patient_id == patient_id)
            .order_by(AssessmentRow.created_at.desc())
            .limit(15)
        ).all()
        assessments = []
        for a in assm_rows:
            summary = json.loads(a.summary_json) if a.summary_json else {}
            assessments.append(
                {
                    "id": a.id,
                    "risk_tier": str(summary.get("highest_severity") or summary.get("risk_tier") or a.completeness_status),
                    "total_alerts": int(summary.get("total_alerts") or 0),
                    "created_at": a.created_at.isoformat() if a.created_at else None,
                }
            )

    rx_history: list[dict[str, Any]] | None = None
    if "prescription.review" in perms:
        ev_rows = db.scalars(
            select(PrescriptionReviewEventRow)
            .where(
                PrescriptionReviewEventRow.patient_id == patient_id,
                PrescriptionReviewEventRow.organization_id == str(context.organization_id),
            )
            .order_by(PrescriptionReviewEventRow.created_at.desc())
            .limit(30)
        ).all()
        rx_history = [
            {
                "id": e.id,
                "job_id": e.job_id,
                "event_type": e.event_type,
                "field_name": e.field_name,
                "reason": e.reason,
                "reviewer_id": e.reviewer_id,
                "created_at": e.created_at.isoformat() if e.created_at else None,
            }
            for e in ev_rows
        ]

    recon_sessions = db.scalars(
        select(MedicationReconciliationSessionRow)
        .where(
            MedicationReconciliationSessionRow.patient_id == patient_id,
            MedicationReconciliationSessionRow.organization_id == str(context.organization_id),
        )
        .order_by(MedicationReconciliationSessionRow.created_at.desc())
        .limit(15)
    ).all()

    safety_alerts: list[dict[str, Any]] | None = None
    escalations: list[dict[str, Any]] | None = None
    if any(p in perms for p in _ALERT_PERMS):
        alert_rows = db.scalars(
            select(AlertRow)
            .join(AssessmentRow, AssessmentRow.id == AlertRow.assessment_id)
            .where(AssessmentRow.patient_id == patient_id)
            .order_by(AlertRow.score.desc())
            .limit(20)
        ).all()
        safety_alerts = [
            {
                "id": a.id,
                "title": a.title,
                "severity": a.severity,
                "issue_type": a.issue_type,
                "review_status": a.review_status,
                "suggested_action": a.suggested_action,
            }
            for a in alert_rows
        ]
        esc_rows = db.scalars(
            select(ClinicalEscalationRow)
            .where(
                ClinicalEscalationRow.patient_id == patient_id,
                ClinicalEscalationRow.organization_id == str(context.organization_id),
            )
            .order_by(ClinicalEscalationRow.created_at.desc())
        ).all()
        escalations = [
            {
                "id": e.id,
                "alert_id": e.alert_id,
                "status": e.status,
                "reason": e.reason,
                "clinician_response": e.clinician_response,
                "created_at": e.created_at.isoformat() if e.created_at else None,
            }
            for e in esc_rows
        ]

    audit_events: list[dict[str, Any]] | None = None
    if "audit.read" in perms:
        audits = db.scalars(
            select(AuditEventRow)
            .where(
                AuditEventRow.patient_id == patient_id,
                AuditEventRow.organization_id == str(context.organization_id),
            )
            .order_by(AuditEventRow.occurred_at.desc())
            .limit(25)
        ).all()
        audit_events = [
            {
                "id": ev.id,
                "action": ev.action,
                "target_type": ev.target_type,
                "target_id": ev.target_id,
                "actor_user_id": ev.actor_user_id,
                "details": json.loads(ev.details_json) if ev.details_json else {},
                "occurred_at": ev.occurred_at.isoformat() if ev.occurred_at else None,
            }
            for ev in audits
        ]

    return {
        "patient": {
            "id": pat.id,
            "display_name": pat.display_name,
            "preferred_name": pat.preferred_name,
            "age": pat.age,
            "weight_kg": pat.weight_kg,
            "egfr": pat.egfr,
            "allergy_status": pat.allergy_status,
            "pregnancy_status": pat.pregnancy_status,
        },
        "verified_medications": [
            {
                "id": m.id,
                "name": m.normalized_name or m.original_name,
                "original_name": m.original_name,
                "strength": m.strength,
                "dose": m.dose,
                "route": m.route,
                "frequency": m.frequency,
                "status": m.status,
                "source": m.source,
                "verification_status": m.verification_status,
                "verified_at": m.verified_at.isoformat() if m.verified_at else None,
                "resolution_status": m.resolution_status,
            }
            for m in verified_meds
        ],
        "unconfirmed_medications": [
            {
                "id": m.id,
                "name": m.normalized_name or m.original_name,
                "original_name": m.original_name,
                "strength": m.strength,
                "dose": m.dose,
                "status": m.status,
                "source": m.source,
                "verification_status": m.verification_status,
                "resolution_status": m.resolution_status,
                "resolution_ambiguity": m.resolution_ambiguity,
            }
            for m in unconfirmed_meds
        ],
        "medication_changes": [
            {
                "id": c.id,
                "patient_medication_id": c.patient_medication_id,
                "change_type": c.change_type,
                "changed_by": c.changed_by,
                "effective_at": c.effective_at.isoformat(),
                "recorded_at": c.recorded_at.isoformat(),
            }
            for c in med_changes
        ],
        "allergies": [
            {
                "id": al.id,
                "substance": al.substance,
                "reaction": al.reaction,
                "severity": al.severity,
                "status": al.clinical_status,
                "source": al.source,
                "verification_status": al.verification_status,
            }
            for al in allergies
        ],
        "conditions": [
            {
                "id": cond.id,
                "condition_name": cond.condition_name,
                "status": cond.clinical_status,
                "source": cond.source,
                "verification_status": cond.verification_status,
            }
            for cond in conditions
        ],
        "observations": [
            {
                "id": obs.id,
                "observation_type": obs.observation_type,
                "value_numeric": obs.value_numeric,
                "value_text": obs.value_text,
                "unit": obs.unit,
                "source": obs.source,
                "verification_status": obs.verification_status,
                "observed_at": obs.observed_at.isoformat() if obs.observed_at else None,
            }
            for obs in observations
        ],
        "documents": documents,
        "assessments": assessments,
        "prescription_review_history": rx_history,
        "reconciliation_sessions": [
            {
                "id": s.id,
                "status": s.status,
                "source_label": s.source_label,
                "created_at": s.created_at.isoformat() if s.created_at else None,
                "completed_at": s.completed_at.isoformat() if s.completed_at else None,
            }
            for s in recon_sessions
        ],
        "safety_alerts": safety_alerts,
        "escalations": escalations,
        "audit_events": audit_events,
    }
