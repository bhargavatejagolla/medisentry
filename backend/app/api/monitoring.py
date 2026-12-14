from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from ..authorization.permissions import AuthorizationContext, bind_rls_context, require_permission
from ..db.session import get_db
from ..services import longitudinal_service, monitoring_service

router = APIRouter(tags=["longitudinal-monitoring"])


class MonitoringScheduleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cadence_days: int = Field(ge=1, le=3650)
    status: Literal["active", "paused"] = "active"


class ReassessmentTriggerRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    trigger_type: Literal[
        "medication_change",
        "observation_change",
        "condition_change",
        "scheduled_due",
        "manual",
    ] = "manual"
    reason: str = Field(min_length=1, max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=128)


@router.get("/patients/{patient_id}/longitudinal-timeline")
def get_patient_longitudinal_timeline(
    patient_id: str,
    event_type: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    before: str | None = Query(default=None),
    context: AuthorizationContext = Depends(require_permission("patient.read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_context(db, context, "patient.read")
    page = longitudinal_service.get_patient_timeline(
        db, patient_id, context, event_type=event_type, limit=limit, before=before
    )
    if page is None:
        raise HTTPException(status_code=404, detail="Patient not found")
    return page


@router.post("/monitoring/process-due")
def process_due_schedules(
    context: AuthorizationContext = Depends(require_permission("patient.update")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_context(db, context, "patient.update")
    return monitoring_service.process_due_monitoring_schedules(db, context, auto_commit=True)


@router.get("/patients/{patient_id}/trends")
def get_patient_trends(
    patient_id: str,
    context: AuthorizationContext = Depends(require_permission("patient.read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_context(db, context, "patient.read")
    trends = longitudinal_service.get_patient_trends(db, patient_id, context)
    if trends is None:
        raise HTTPException(status_code=404, detail="Patient not found")
    return trends


@router.get("/monitoring/overview")
def get_monitoring_overview(
    context: AuthorizationContext = Depends(require_permission("patient.read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_context(db, context, "patient.read")
    return monitoring_service.get_monitoring_overview(db, context)


@router.post("/monitoring/patients/{patient_id}/schedule")
def set_monitoring_schedule(
    patient_id: str,
    payload: MonitoringScheduleRequest,
    context: AuthorizationContext = Depends(require_permission("patient.update")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_context(db, context, "patient.update")
    res = monitoring_service.upsert_monitoring_schedule(
        db, patient_id, payload.cadence_days, payload.status, context
    )
    if res is None:
        raise HTTPException(status_code=404, detail="Patient not found")
    return res


@router.post("/monitoring/patients/{patient_id}/reassess-request")
def create_reassessment_request(
    patient_id: str,
    payload: ReassessmentTriggerRequest,
    context: AuthorizationContext = Depends(require_permission("patient.update")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_context(db, context, "patient.update")
    res = monitoring_service.trigger_reassessment_request(
        db,
        patient_id,
        trigger_type=payload.trigger_type,
        reason=payload.reason,
        context=context,
        idempotency_key=payload.idempotency_key,
    )
    if res is None:
        raise HTTPException(status_code=404, detail="Patient not found")
    return res


@router.post("/monitoring/requests/{request_id}/dismiss")
def dismiss_reassessment_request(
    request_id: str,
    context: AuthorizationContext = Depends(require_permission("patient.update")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_context(db, context, "patient.update")
    res = monitoring_service.dismiss_reassessment_request(db, request_id, context)
    if res is None:
        raise HTTPException(status_code=404, detail="Reassessment request not found")
    return res
