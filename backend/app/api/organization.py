from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import case, exists, func, select
from sqlalchemy.orm import Session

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
    OrganizationAccessRequestRow,
    OrganizationMembershipRow,
    OrganizationRow,
    PatientRow,
    PrescriptionProcessingJobRow,
    PrescriptionReconciliationRow,
    ProfileRow,
)
from ..db.session import get_db

router = APIRouter(prefix="/organization", tags=["organization"])


@router.get("/overview")
def get_organization_overview(
    context: AuthorizationContext = Depends(
        require_any_permission("organization.manage", "membership.read")
    ),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return non-PHI organization overview metrics, workload counts, and recent audit activity."""
    effective_perm = (
        "organization.manage"
        if "organization.manage" in context.permissions
        else "membership.read"
    )
    bind_rls_context(db, context, effective_perm)

    org_id = str(context.organization_id)
    org = db.scalar(select(OrganizationRow).where(OrganizationRow.id == org_id))
    if org is None:
        raise HTTPException(status_code=404, detail="Organization not found")

    # Membership counts by distinct user_id (a user may hold multiple role rows)
    membership_row = db.execute(
        select(
            func.count(
                func.distinct(
                    case(
                        (OrganizationMembershipRow.status == "active", OrganizationMembershipRow.user_id),
                        else_=None,
                    )
                )
            ).label("active_count"),
            func.count(
                func.distinct(
                    case(
                        (OrganizationMembershipRow.status == "suspended", OrganizationMembershipRow.user_id),
                        else_=None,
                    )
                )
            ).label("suspended_count"),
            func.count(
                func.distinct(
                    case(
                        (OrganizationMembershipRow.status != "revoked", OrganizationMembershipRow.user_id),
                        else_=None,
                    )
                )
            ).label("total_count"),
        ).where(OrganizationMembershipRow.organization_id == org_id)
    ).one()

    # Access request counts
    req_rows = db.execute(
        select(
            OrganizationAccessRequestRow.status,
            func.count(OrganizationAccessRequestRow.id),
        )
        .where(OrganizationAccessRequestRow.organization_id == org_id)
        .group_by(OrganizationAccessRequestRow.status)
    ).all()
    req_counts = {str(status_val): int(cnt) for status_val, cnt in req_rows}

    # Alert & escalation workload (non-PHI aggregate counts: alert.read or organization.manage)
    active_escalations: int | None = None
    unassigned_escalations: int | None = None
    open_safety_findings: int | None = None
    high_severity_findings: int | None = None
    moderate_severity_findings: int | None = None

    if "alert.read" in context.permissions or "organization.manage" in context.permissions:
        alert_agg = db.execute(
            select(
                func.count(AlertRow.id).label("open_total"),
                func.coalesce(
                    func.sum(case((AlertRow.severity == "high", 1), else_=0)), 0
                ).label("high_count"),
                func.coalesce(
                    func.sum(case((AlertRow.severity == "moderate", 1), else_=0)), 0
                ).label("moderate_count"),
            )
            .join(AssessmentRow, AssessmentRow.id == AlertRow.assessment_id)
            .join(PatientRow, PatientRow.id == AssessmentRow.patient_id)
            .where(
                PatientRow.organization_id == org_id,
                AlertRow.review_status == "open",
            )
        ).one()
        open_safety_findings = int(alert_agg.open_total or 0)
        high_severity_findings = int(alert_agg.high_count or 0)
        moderate_severity_findings = int(alert_agg.moderate_count or 0)

        esc_agg = db.execute(
            select(
                func.count(ClinicalEscalationRow.id).label("active_total"),
                func.coalesce(
                    func.sum(
                        case(
                            (ClinicalEscalationRow.assigned_clinician_user_id.is_(None), 1),
                            else_=0,
                        )
                    ),
                    0,
                ).label("unassigned_total"),
            ).where(
                ClinicalEscalationRow.organization_id == org_id,
                ClinicalEscalationRow.status.in_(("open", "acknowledged", "responded")),
            )
        ).one()
        active_escalations = int(esc_agg.active_total or 0)
        unassigned_escalations = int(esc_agg.unassigned_total or 0)

    # Pending reconciliations (verified OCR jobs not yet reconciled)
    pending_reconciliations: int | None = None
    if any(
        perm in context.permissions
        for perm in ("prescription.review", "prescription.reconcile", "organization.manage")
    ):
        recon_count = db.scalar(
            select(func.count(PrescriptionProcessingJobRow.id)).where(
                PrescriptionProcessingJobRow.organization_id == org_id,
                PrescriptionProcessingJobRow.status == "verified",
                ~exists(
                    select(PrescriptionReconciliationRow.id).where(
                        PrescriptionReconciliationRow.job_id == PrescriptionProcessingJobRow.id
                    )
                ),
            )
        )
        pending_reconciliations = int(recon_count or 0)

    # Recent audit activity & 24h count (permission-gated: audit.read)
    recent_audit_events_24h: int | None = None
    recent_activity: list[dict[str, Any]] | None = None
    if "audit.read" in context.permissions:
        cutoff = datetime.now(UTC) - timedelta(hours=24)
        events_24h = db.scalar(
            select(func.count(AuditEventRow.id)).where(
                AuditEventRow.organization_id == org_id,
                AuditEventRow.occurred_at >= cutoff,
            )
        )
        recent_audit_events_24h = int(events_24h or 0)

        activity_rows = db.execute(
            select(AuditEventRow, ProfileRow.display_name)
            .outerjoin(ProfileRow, ProfileRow.id == AuditEventRow.actor_user_id)
            .where(AuditEventRow.organization_id == org_id)
            .order_by(AuditEventRow.occurred_at.desc(), AuditEventRow.id.desc())
            .limit(12)
        ).all()
        recent_activity = [
            {
                "id": str(event.id),
                "actor_id": str(event.actor_user_id) if event.actor_user_id else None,
                "actor_name": actor_display_name,
                "action": str(event.action),
                "target_type": str(event.target_type),
                "target_id": str(event.target_id) if event.target_id else None,
                "outcome": str(event.outcome),
                "occurred_at": event.occurred_at.isoformat() if event.occurred_at else None,
            }
            for event, actor_display_name in activity_rows
        ]

    return {
        "organization": {
            "id": str(org.id),
            "name": str(org.name),
            "slug": str(org.slug),
            "status": str(org.status),
            "effective_roles": sorted(str(role) for role in context.role_keys),
        },
        "memberships": {
            "active": int(membership_row.active_count or 0),
            "suspended": int(membership_row.suspended_count or 0),
            "total": int(membership_row.total_count or 0),
        },
        "access_requests": {
            "pending": req_counts.get("pending", 0),
            "approved": req_counts.get("approved", 0),
            "rejected": req_counts.get("rejected", 0),
        },
        "operations": {
            "active_escalations": active_escalations,
            "open_safety_findings": open_safety_findings,
            "high_severity_findings": high_severity_findings,
            "moderate_severity_findings": moderate_severity_findings,
            "unassigned_escalations": unassigned_escalations,
            "pending_reconciliations": pending_reconciliations,
            "recent_audit_events_24h": recent_audit_events_24h,
        },
        "recent_activity": recent_activity,
        "reporting_window_hours": 24,
        "generated_at": datetime.now(UTC).isoformat(),
    }
