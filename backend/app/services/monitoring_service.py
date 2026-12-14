"""Phase 7.6–7.7: Configurable monitoring schedules, due-schedule processor & idempotent reassessment requests."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..authorization.patient_access import patient_access_exists
from ..authorization.permissions import AuthorizationContext
from ..db.models import (
    AssessmentRow,
    AuditEventRow,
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


def _serialize_request(req: ReassessmentRequestRow, *, reused: bool) -> dict[str, Any]:
    return {
        "id": req.id,
        "patient_id": req.patient_id,
        "trigger_type": req.trigger_type,
        "reason": req.reason,
        "status": req.status,
        "due_at": _iso(req.due_at),
        "idempotent_reused": reused,
    }


def trigger_reassessment_request(
    db: Session,
    patient_id: str,
    *,
    trigger_type: str,
    reason: str,
    context: AuthorizationContext | None = None,
    organization_id: str | None = None,
    created_by: str | None = None,
    trigger_ref_id: str | None = None,
    idempotency_key: str | None = None,
    due_at: datetime | None = None,
    auto_commit: bool = True,
    verify_access: bool = True,
) -> dict[str, Any] | None:
    actor_id: str | None = None
    if verify_access and context is not None:
        patient = db.scalar(
            select(PatientRow).where(
                PatientRow.id == patient_id,
                PatientRow.organization_id == str(context.organization_id),
                patient_access_exists(context, PatientRow.id, "write"),
            )
        )
        if patient is None:
            return None
        org_id = str(context.organization_id)
        actor_id = str(context.user_id)
    else:
        org_id = organization_id or (str(context.organization_id) if context else "")
        if not org_id:
            org_id = str(db.scalar(select(PatientRow.organization_id).where(PatientRow.id == patient_id)) or "")
        actor_id = created_by or (str(context.user_id) if context else None)

    if idempotency_key:
        existing = db.scalar(
            select(ReassessmentRequestRow).where(
                ReassessmentRequestRow.organization_id == org_id,
                ReassessmentRequestRow.patient_id == patient_id,
                ReassessmentRequestRow.idempotency_key == idempotency_key,
            )
        )
        if existing is not None:
            return _serialize_request(existing, reused=True)
    else:
        pending_same = db.scalar(
            select(ReassessmentRequestRow).where(
                ReassessmentRequestRow.organization_id == org_id,
                ReassessmentRequestRow.patient_id == patient_id,
                ReassessmentRequestRow.trigger_type == trigger_type,
                ReassessmentRequestRow.status == "pending",
            )
        )
        if pending_same is not None:
            return _serialize_request(pending_same, reused=True)

    now = datetime.now(UTC)
    req = ReassessmentRequestRow(
        id=str(uuid4()),
        organization_id=org_id,
        patient_id=patient_id,
        trigger_type=trigger_type,
        trigger_ref_id=trigger_ref_id,
        reason=reason.strip(),
        status="pending",
        due_at=due_at or now,
        idempotency_key=idempotency_key,
        created_by=actor_id,
        created_at=now,
    )
    try:
        with db.begin_nested():
            db.add(req)
            db.flush()
    except IntegrityError:
        if idempotency_key:
            winner = db.scalar(
                select(ReassessmentRequestRow).where(
                    ReassessmentRequestRow.organization_id == org_id,
                    ReassessmentRequestRow.patient_id == patient_id,
                    ReassessmentRequestRow.idempotency_key == idempotency_key,
                )
            )
            if winner is not None:
                return _serialize_request(winner, reused=True)
        else:
            winner = db.scalar(
                select(ReassessmentRequestRow).where(
                    ReassessmentRequestRow.organization_id == org_id,
                    ReassessmentRequestRow.patient_id == patient_id,
                    ReassessmentRequestRow.trigger_type == trigger_type,
                    ReassessmentRequestRow.status == "pending",
                    ReassessmentRequestRow.idempotency_key.is_(None),
                )
            )
            if winner is not None:
                return _serialize_request(winner, reused=True)
        raise

    if auto_commit:
        db.commit()
        db.refresh(req)
    return _serialize_request(req, reused=False)


def process_due_monitoring_schedules(
    db: Session,
    context: AuthorizationContext | None = None,
    *,
    now: datetime | None = None,
    auto_commit: bool = True,
) -> dict[str, Any]:
    """Idempotently enqueue scheduled_due reassessment requests for any due active schedules."""
    ref_now = _as_utc(now) or datetime.now(UTC)
    stmt = select(MonitoringScheduleRow).where(
        MonitoringScheduleRow.status == "active",
        MonitoringScheduleRow.next_due_at <= ref_now,
    )
    if context is not None:
        stmt = stmt.where(
            MonitoringScheduleRow.organization_id == str(context.organization_id),
            patient_access_exists(context, MonitoringScheduleRow.patient_id, "read"),
        )
    due_schedules = list(db.scalars(stmt).all())

    created_count = 0
    reused_count = 0
    for sched in due_schedules:
        due_iso = _iso(sched.next_due_at) or ref_now.isoformat()
        idem_key = f"sched:{sched.patient_id}:{due_iso}"
        res = trigger_reassessment_request(
            db,
            sched.patient_id,
            trigger_type="scheduled_due",
            reason=f"Scheduled {sched.cadence_days}-day monitoring reassessment due ({due_iso[:10]}).",
            context=context,
            organization_id=sched.organization_id,
            created_by=str(context.user_id) if context else sched.created_by,
            trigger_ref_id=sched.id,
            idempotency_key=idem_key,
            due_at=sched.next_due_at,
            auto_commit=False,
            verify_access=False,
        )
        if res is not None:
            if res["idempotent_reused"]:
                reused_count += 1
            else:
                created_count += 1
                db.add(
                    AuditEventRow(
                        organization_id=sched.organization_id,
                        patient_id=sched.patient_id,
                        actor_user_id=str(context.user_id) if context else sched.created_by,
                        action="monitoring_schedule_processed",
                        target_type="reassessment_request",
                        target_id=res["id"],
                        details_json=f'{{"schedule_id":"{sched.id}","cadence_days":{sched.cadence_days}}}',
                        occurred_at=ref_now,
                    )
                )

    if auto_commit and (created_count > 0):
        db.commit()
    return {
        "processed_schedules": len(due_schedules),
        "created_requests": created_count,
        "reused_requests": reused_count,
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
    """Strictly read-only overview of pending reassessment requests and monitoring schedules."""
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

    from .monitoring_worker import get_worker_status

    return {
        "counts": {
            "pending_requests": len(request_items),
            "active_schedules": sum(1 for s in schedules if s.status == "active"),
            "overdue_schedules": overdue_count,
        },
        "worker_status": get_worker_status(),
        "pending_requests": request_items,
        "schedules": schedule_items,
    }
