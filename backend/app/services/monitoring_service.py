"""Phase 7.6–7.7: Configurable monitoring schedules & idempotent reassessment requests."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..authorization.patient_access import patient_access_exists
from ..authorization.permissions import AuthorizationContext
from ..db.models import (
    AssessmentRow,
    MonitoringScheduleRow,
    PatientRow,
    ReassessmentRequestRow,
)


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _iso(dt: datetime | None) -> str | None:
    utc_dt = _as_utc(dt)
    return utc_dt.isoformat() if utc_dt is not None else None


def upsert_monitoring_schedule(
    db: Session,
    patient_id: str,
    cadence_days: int,
    status: str,
    context: AuthorizationContext,
) -> dict[str, Any] | None:
    patient = db.scalar(
        select(PatientRow).where(
            PatientRow.id == patient_id,
            PatientRow.organization_id == str(context.organization_id),
            patient_access_exists(context, PatientRow.id, "write"),
        )
    )
    if patient is None:
        return None

    now = datetime.now(UTC)
    last_assessed = _as_utc(
        db.scalar(select(func.max(AssessmentRow.created_at)).where(AssessmentRow.patient_id == patient_id))
    )
    anchor = last_assessed or now
    next_due = anchor + timedelta(days=cadence_days)

    row = db.scalar(
        select(MonitoringScheduleRow).where(MonitoringScheduleRow.patient_id == patient_id)
    )
    if row is None:
        row = MonitoringScheduleRow(
            id=str(uuid4()),
            organization_id=str(context.organization_id),
            patient_id=patient_id,
            cadence_days=cadence_days,
            status=status,
            last_assessed_at=last_assessed,
            next_due_at=next_due,
            created_by=str(context.user_id),
            created_at=now,
            updated_at=now,
        )
        db.add(row)
    else:
        row.cadence_days = cadence_days
        row.status = status
        row.last_assessed_at = last_assessed
        row.next_due_at = next_due
        row.updated_at = now

    db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "patient_id": row.patient_id,
        "cadence_days": row.cadence_days,
        "status": row.status,
        "last_assessed_at": _iso(row.last_assessed_at),
        "next_due_at": _iso(row.next_due_at),
    }


def trigger_reassessment_request(
    db: Session,
    patient_id: str,
    *,
    trigger_type: str,
    reason: str,
    context: AuthorizationContext,
    trigger_ref_id: str | None = None,
    idempotency_key: str | None = None,
    due_at: datetime | None = None,
) -> dict[str, Any] | None:
    patient = db.scalar(
        select(PatientRow).where(
            PatientRow.id == patient_id,
            PatientRow.organization_id == str(context.organization_id),
            patient_access_exists(context, PatientRow.id, "write"),
        )
    )
    if patient is None:
        return None

    if idempotency_key:
        existing = db.scalar(
            select(ReassessmentRequestRow).where(
                ReassessmentRequestRow.idempotency_key == idempotency_key
            )
        )
        if existing is not None:
            return {
                "id": existing.id,
                "patient_id": existing.patient_id,
                "trigger_type": existing.trigger_type,
                "reason": existing.reason,
                "status": existing.status,
                "due_at": _iso(existing.due_at),
                "idempotent_reused": True,
            }

    # Also avoid duplicate pending requests for the exact same patient + trigger_type when no key given
    if not idempotency_key:
        pending_same = db.scalar(
            select(ReassessmentRequestRow).where(
                ReassessmentRequestRow.patient_id == patient_id,
                ReassessmentRequestRow.trigger_type == trigger_type,
                ReassessmentRequestRow.status == "pending",
            )
        )
        if pending_same is not None:
            return {
                "id": pending_same.id,
                "patient_id": pending_same.patient_id,
                "trigger_type": pending_same.trigger_type,
                "reason": pending_same.reason,
                "status": pending_same.status,
                "due_at": _iso(pending_same.due_at),
                "idempotent_reused": True,
            }

    now = datetime.now(UTC)
    req = ReassessmentRequestRow(
        id=str(uuid4()),
        organization_id=str(context.organization_id),
        patient_id=patient_id,
        trigger_type=trigger_type,
        trigger_ref_id=trigger_ref_id,
        reason=reason.strip(),
        status="pending",
        due_at=due_at or now,
        idempotency_key=idempotency_key,
        created_by=str(context.user_id),
        created_at=now,
    )
    db.add(req)
    db.commit()
    db.refresh(req)
    return {
        "id": req.id,
        "patient_id": req.patient_id,
        "trigger_type": req.trigger_type,
        "reason": req.reason,
        "status": req.status,
        "due_at": _iso(req.due_at),
        "idempotent_reused": False,
    }


def dismiss_reassessment_request(
    db: Session,
    request_id: str,
    context: AuthorizationContext,
) -> dict[str, Any] | None:
    req = db.scalar(
        select(ReassessmentRequestRow)
        .join(PatientRow, PatientRow.id == ReassessmentRequestRow.patient_id)
        .where(
            ReassessmentRequestRow.id == request_id,
            PatientRow.organization_id == str(context.organization_id),
            patient_access_exists(context, PatientRow.id, "write"),
        )
    )
    if req is None:
        return None
    req.status = "dismissed"
    req.resolved_at = datetime.now(UTC)
    db.commit()
    return {"id": req.id, "status": req.status}


def complete_pending_reassessments_for_assessment(
    db: Session,
    patient_id: str,
    assessment_id: str,
    assessed_at: datetime | None = None,
) -> None:
    """Resolve pending reassessment requests and advance any active schedule when an assessment completes."""
    now = assessed_at or datetime.now(UTC)
    pending = list(
        db.scalars(
            select(ReassessmentRequestRow).where(
                ReassessmentRequestRow.patient_id == patient_id,
                ReassessmentRequestRow.status == "pending",
            )
        ).all()
    )
    for req in pending:
        req.status = "completed"
        req.completed_assessment_id = assessment_id
        req.resolved_at = now

    schedule = db.scalar(
        select(MonitoringScheduleRow).where(MonitoringScheduleRow.patient_id == patient_id)
    )
    if schedule is not None:
        schedule.last_assessed_at = now
        schedule.next_due_at = now + timedelta(days=schedule.cadence_days)
        schedule.updated_at = now


def get_monitoring_overview(
    db: Session,
    context: AuthorizationContext,
) -> dict[str, Any]:
    accessible_patient_ids = (
        select(PatientRow.id)
        .where(
            PatientRow.organization_id == str(context.organization_id),
            patient_access_exists(context, PatientRow.id, "read"),
        )
        .subquery()
    )

    now = datetime.now(UTC)
    schedules = list(
        db.scalars(
            select(MonitoringScheduleRow)
            .where(MonitoringScheduleRow.patient_id.in_(select(accessible_patient_ids.c.id)))
            .order_by(MonitoringScheduleRow.next_due_at.asc())
        ).all()
    )
    requests = list(
        db.scalars(
            select(ReassessmentRequestRow)
            .where(
                ReassessmentRequestRow.patient_id.in_(select(accessible_patient_ids.c.id)),
                ReassessmentRequestRow.status == "pending",
            )
            .order_by(ReassessmentRequestRow.created_at.desc())
        ).all()
    )

    pids = {s.patient_id for s in schedules} | {r.patient_id for r in requests}
    patient_names: dict[str, str] = {}
    if pids:
        for p in db.scalars(select(PatientRow).where(PatientRow.id.in_(pids))).all():
            patient_names[p.id] = p.display_name or p.preferred_name or p.id

    overdue_count = 0
    schedule_items: list[dict[str, Any]] = []
    for s in schedules:
        due_utc = _as_utc(s.next_due_at)
        is_overdue = bool(s.status == "active" and due_utc is not None and due_utc < now)
        if is_overdue:
            overdue_count += 1
        schedule_items.append(
            {
                "id": s.id,
                "patient_id": s.patient_id,
                "patient_display_name": patient_names.get(s.patient_id, s.patient_id),
                "cadence_days": s.cadence_days,
                "status": s.status,
                "is_overdue": is_overdue,
                "last_assessed_at": _iso(s.last_assessed_at),
                "next_due_at": due_utc.isoformat() if due_utc else None,
            }
        )

    request_items = [
        {
            "id": r.id,
            "patient_id": r.patient_id,
            "patient_display_name": patient_names.get(r.patient_id, r.patient_id),
            "trigger_type": r.trigger_type,
            "reason": r.reason,
            "status": r.status,
            "due_at": _iso(r.due_at),
            "created_at": _iso(r.created_at),
        }
        for r in requests
    ]

    return {
        "counts": {
            "pending_requests": len(request_items),
            "active_schedules": sum(1 for s in schedules if s.status == "active"),
            "overdue_schedules": overdue_count,
        },
        "pending_requests": request_items,
        "schedules": schedule_items,
    }
