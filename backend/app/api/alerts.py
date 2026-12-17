from __future__ import annotations

from datetime import UTC, datetime
import json
from typing import Any, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..authorization.patient_access import patient_access_exists, require_patient_access
from ..authorization.permissions import AuthorizationContext, bind_rls_context, require_permission
from ..db.models import (
    AlertRow,
    AssessmentRow,
    AuditEventRow,
    ClinicalEscalationRow,
    OperationalNotificationRow,
    OrganizationMembershipRow,
    PatientRow,
    PermissionRow,
    ProfileRow,
    RolePermissionRow,
)
from ..db.session import get_db
from ..services import assessment_service

router = APIRouter(prefix="/alerts", tags=["alerts"])


class AlertReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["acknowledge", "investigate", "escalate", "dismiss", "resolve", "reopen"]
    reason: str | None = None
    note: str | None = None
    expected_version: int | None = None


class AlertAssignRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    assigned_to_user_id: str | None = None
    reason: str | None = None
    expected_version: int | None = None


@router.get("/assignable-members")
def list_assignable_members(
    permission: Literal["alert.review", "assessment.run"] = Query(default="alert.review"),
    context: AuthorizationContext = Depends(require_permission("alert.review")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    bind_rls_context(db, context, "alert.review")
    return assessment_service.list_assignable_members(db, context, required_permission=permission)


@router.post("/{alert_id}/review")
def review_alert(
    alert_id: str, payload: AlertReviewRequest,
    context: AuthorizationContext = Depends(require_permission("alert.review")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if payload.action in {"resolve", "dismiss"} and "assessment.run" not in context.permissions:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Medically clearing (resolving or dismissing) a safety alert requires clinician authority; escalate to a clinician instead.",
        )
    # Set transaction-local identity/permission context before any query or write.
    # alert_reviews RLS requires authenticated patient-level write access.
    bind_rls_context(db, context, "alert.review")
    try:
        updated = assessment_service.review_alert(
            db,
            alert_id,
            payload.action,
            payload.reason,
            context,
            note=payload.note,
            expected_version=payload.expected_version,
        )
    except assessment_service.ReviewConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if updated is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    return updated


@router.get("/{alert_id}")
def get_alert(
    alert_id: str,
    context: AuthorizationContext = Depends(require_permission("alert.read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_context(db, context, "alert.read")
    detail = assessment_service.get_alert_detail(db, alert_id, context)
    if detail is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    return detail


@router.post("/{alert_id}/assign")
def assign_alert(
    alert_id: str,
    payload: AlertAssignRequest,
    context: AuthorizationContext = Depends(require_permission("alert.review")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_context(db, context, "alert.review")
    try:
        updated = assessment_service.assign_alert(
            db,
            alert_id,
            payload.assigned_to_user_id,
            payload.reason,
            context,
            expected_version=payload.expected_version,
        )
    except assessment_service.ReviewConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if updated is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    return updated


@router.get("/{alert_id}/timeline")
def get_alert_timeline(
    alert_id: str,
    context: AuthorizationContext = Depends(require_permission("alert.read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    bind_rls_context(db, context, "alert.read")
    timeline = assessment_service.get_alert_timeline(db, alert_id, context)
    if timeline is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    return timeline


@router.get("/{alert_id}/reviews")
def list_alert_reviews(
    alert_id: str,
    context: AuthorizationContext = Depends(require_permission("alert.read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    bind_rls_context(db, context, "alert.read")
    reviews = assessment_service.get_alert_review_history(db, alert_id, context)
    if reviews is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    return reviews


class EscalationCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(min_length=3, max_length=2000)
    clinical_summary: str | None = Field(default=None, max_length=4000)
    assigned_clinician_user_id: str | None = Field(default=None, max_length=64)
    expected_alert_version: int | None = None


class EscalationRespondRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["acknowledge", "respond", "close"]
    response_note: str | None = Field(default=None, max_length=4000)
    expected_version: int | None = Field(default=None, ge=1)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=128)


_ESCALATION_TRANSITIONS: dict[str, set[str]] = {
    "open": {"acknowledge", "respond", "close"},
    "acknowledged": {"respond", "close"},
    "responded": {"close"},
    "closed": set(),
}


def _serialize_escalation(
    row: ClinicalEscalationRow,
    names: dict[str, str],
) -> dict[str, Any]:
    return {
        "id": row.id,
        "organization_id": row.organization_id,
        "patient_id": row.patient_id,
        "alert_id": row.alert_id,
        "escalated_by_user_id": row.escalated_by_user_id,
        "escalated_by_name": names.get(row.escalated_by_user_id, "Pharmacist"),
        "assigned_clinician_user_id": row.assigned_clinician_user_id,
        "assigned_clinician_name": (
            names.get(row.assigned_clinician_user_id)
            if row.assigned_clinician_user_id
            else None
        ),
        "reason": row.reason,
        "clinical_summary": row.clinical_summary,
        "status": row.status,
        "version": row.version,
        "clinician_response": row.clinician_response,
        "responded_by_user_id": row.responded_by_user_id,
        "responded_by_name": (
            names.get(row.responded_by_user_id) if row.responded_by_user_id else None
        ),
        "responded_at": row.responded_at.isoformat() if row.responded_at else None,
        "closed_at": row.closed_at.isoformat() if row.closed_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


@router.get("/{alert_id}/escalations")
def list_alert_escalations(
    alert_id: str,
    context: AuthorizationContext = Depends(require_permission("alert.read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    bind_rls_context(db, context, "alert.read")
    alert = assessment_service.get_alert_detail(db, alert_id, context)
    if alert is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    rows = db.scalars(
        select(ClinicalEscalationRow)
        .where(
            ClinicalEscalationRow.alert_id == alert_id,
            ClinicalEscalationRow.organization_id == str(context.organization_id),
        )
        .order_by(ClinicalEscalationRow.created_at.desc())
    ).all()
    user_ids = {
        uid
        for r in rows
        for uid in (r.escalated_by_user_id, r.assigned_clinician_user_id, r.responded_by_user_id)
        if uid
    }
    names = (
        {
            p.id: (p.display_name or p.email or "")
            for p in db.scalars(select(ProfileRow).where(ProfileRow.id.in_(user_ids))).all()
        }
        if user_ids
        else {}
    )
    return [_serialize_escalation(r, names) for r in rows]


@router.post("/{alert_id}/escalations", status_code=status.HTTP_201_CREATED)
def create_alert_escalation(
    alert_id: str,
    payload: EscalationCreateRequest,
    context: AuthorizationContext = Depends(require_permission("alert.review")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_context(db, context, "alert.review")
    alert_row = db.scalar(
        select(AlertRow)
        .join(AssessmentRow, AssessmentRow.id == AlertRow.assessment_id)
        .join(PatientRow, PatientRow.id == AssessmentRow.patient_id)
        .where(
            AlertRow.id == alert_id,
            PatientRow.organization_id == str(context.organization_id),
            patient_access_exists(context, PatientRow.id, "write"),
        )
    )
    if alert_row is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    patient_id = db.scalar(
        select(AssessmentRow.patient_id).where(AssessmentRow.id == alert_row.assessment_id)
    )
    assert patient_id is not None

    if payload.assigned_clinician_user_id:
        eligible_clinician = db.scalar(
            select(OrganizationMembershipRow.id)
            .join(ProfileRow, ProfileRow.id == OrganizationMembershipRow.user_id)
            .join(
                RolePermissionRow,
                RolePermissionRow.role_id == OrganizationMembershipRow.role_id,
            )
            .join(PermissionRow, PermissionRow.id == RolePermissionRow.permission_id)
            .where(
                OrganizationMembershipRow.organization_id == str(context.organization_id),
                OrganizationMembershipRow.user_id == payload.assigned_clinician_user_id,
                OrganizationMembershipRow.status == "active",
                ProfileRow.status == "active",
                PermissionRow.code == "assessment.run",
            )
        )
        if eligible_clinician is None:
            raise HTTPException(
                status_code=422,
                detail="Assigned user must hold active clinician authority (assessment.run) in this organization",
            )

    if alert_row.review_status in {"open", "under_investigation"}:
        try:
            assessment_service.review_alert(
                db,
                alert_id,
                "escalate",
                payload.reason,
                context,
                note=payload.clinical_summary,
                expected_version=payload.expected_alert_version,
            )
        except assessment_service.ReviewConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    now = datetime.now(UTC)
    esc = ClinicalEscalationRow(
        id=str(uuid4()),
        organization_id=str(context.organization_id),
        patient_id=patient_id,
        alert_id=alert_id,
        escalated_by_user_id=str(context.user_id),
        assigned_clinician_user_id=payload.assigned_clinician_user_id,
        reason=payload.reason.strip(),
        clinical_summary=payload.clinical_summary.strip() if payload.clinical_summary else None,
        status="open",
        created_at=now,
        updated_at=now,
    )
    db.add(esc)
    if payload.assigned_clinician_user_id:
        db.add(
            OperationalNotificationRow(
                id=str(uuid4()),
                organization_id=str(context.organization_id),
                recipient_user_id=payload.assigned_clinician_user_id,
                event_type="clinical_escalation",
                title=f"Safety alert escalated: {alert_row.title}",
                body=payload.reason.strip()[:300],
                resource_type="clinical_escalation",
                resource_id=esc.id,
            )
        )
    db.add(
        AuditEventRow(
            organization_id=str(context.organization_id),
            patient_id=patient_id,
            actor_user_id=str(context.user_id),
            action="clinical_escalation_created",
            target_type="clinical_escalation",
            target_id=esc.id,
            details_json=json.dumps(
                {
                    "alert_id": alert_id,
                    "assigned_clinician_user_id": payload.assigned_clinician_user_id,
                    "reason": esc.reason,
                }
            ),
        )
    )
    db.commit()
    db.refresh(esc)
    user_ids = {u for u in (esc.escalated_by_user_id, esc.assigned_clinician_user_id) if u}
    names = {
        p.id: (p.display_name or p.email or "")
        for p in db.scalars(select(ProfileRow).where(ProfileRow.id.in_(user_ids))).all()
    }
    return _serialize_escalation(esc, names)


@router.post("/escalations/{escalation_id}/respond")
def respond_to_escalation(
    escalation_id: str,
    payload: EscalationRespondRequest,
    context: AuthorizationContext = Depends(require_permission("assessment.run")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_context(db, context, "assessment.run")
    esc = db.scalar(
        select(ClinicalEscalationRow).where(
            ClinicalEscalationRow.id == escalation_id,
            ClinicalEscalationRow.organization_id == str(context.organization_id),
        )
    )
    if esc is None:
        raise HTTPException(status_code=404, detail="Clinical escalation not found")
    require_patient_access(db, context, esc.patient_id, "write")

    is_supervisor = (
        "organization.manage" in context.permissions
        or "platform.manage" in context.permissions
    )
    if (
        esc.assigned_clinician_user_id is not None
        and str(context.user_id) != str(esc.assigned_clinician_user_id)
        and not is_supervisor
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the assigned clinician or an organization supervisor may respond to this escalation.",
        )

    clean_idem = payload.idempotency_key.strip() if payload.idempotency_key else None
    if clean_idem and esc.last_idempotency_key == clean_idem:
        user_ids = {
            u
            for u in (esc.escalated_by_user_id, esc.assigned_clinician_user_id, esc.responded_by_user_id)
            if u
        }
        names = (
            {
                p.id: (p.display_name or p.email or "")
                for p in db.scalars(select(ProfileRow).where(ProfileRow.id.in_(user_ids))).all()
            }
            if user_ids
            else {}
        )
        return _serialize_escalation(esc, names)

    allowed_actions = _ESCALATION_TRANSITIONS.get(esc.status, set())
    if payload.action not in allowed_actions:
        raise HTTPException(
            status_code=409,
            detail=f"Cannot '{payload.action}' an escalation in status '{esc.status}'.",
        )

    current_version = esc.version
    if payload.expected_version is not None and payload.expected_version != current_version:
        raise HTTPException(
            status_code=409,
            detail=f"Escalation was modified concurrently (expected version {payload.expected_version}, current {current_version}).",
        )

    now = datetime.now(UTC)
    new_status = esc.status
    new_response = esc.clinician_response
    new_responder = esc.responded_by_user_id
    new_responded_at = esc.responded_at
    new_closed_at = esc.closed_at

    if payload.action == "acknowledge":
        new_status = "acknowledged"
    elif payload.action == "respond":
        if not (payload.response_note and payload.response_note.strip()):
            raise HTTPException(status_code=422, detail="A clinician response note is required")
        new_status = "responded"
        new_response = payload.response_note.strip()
        new_responder = str(context.user_id)
        new_responded_at = now
    else:
        new_status = "closed"
        if payload.response_note and payload.response_note.strip():
            new_response = payload.response_note.strip()
        new_responder = str(context.user_id)
        new_responded_at = new_responded_at or now
        new_closed_at = now

    cas_res = db.execute(
        update(ClinicalEscalationRow)
        .where(
            ClinicalEscalationRow.id == esc.id,
            ClinicalEscalationRow.version == current_version,
        )
        .values(
            status=new_status,
            clinician_response=new_response,
            responded_by_user_id=new_responder,
            responded_at=new_responded_at,
            closed_at=new_closed_at,
            version=current_version + 1,
            last_idempotency_key=clean_idem or esc.last_idempotency_key,
            updated_at=now,
        )
    )
    if getattr(cas_res, "rowcount", 0) != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="Escalation was modified concurrently by another reviewer.")

    db.add(
        OperationalNotificationRow(
            id=str(uuid4()),
            organization_id=str(context.organization_id),
            recipient_user_id=esc.escalated_by_user_id,
            event_type="clinical_escalation_updated",
            title=f"Clinician {payload.action}ed escalation",
            body=(payload.response_note or f"Escalation marked {new_status}")[:300],
            resource_type="clinical_escalation",
            resource_id=esc.id,
        )
    )
    db.add(
        AuditEventRow(
            organization_id=str(context.organization_id),
            patient_id=esc.patient_id,
            actor_user_id=str(context.user_id),
            action="clinical_escalation_responded",
            target_type="clinical_escalation",
            target_id=esc.id,
            details_json=json.dumps(
                {
                    "action": payload.action,
                    "previous_status": esc.status,
                    "new_status": new_status,
                    "version": current_version + 1,
                    "supervisor_override": (
                        esc.assigned_clinician_user_id is not None
                        and str(context.user_id) != str(esc.assigned_clinician_user_id)
                    ),
                }
            ),
        )
    )
    db.commit()
    db.refresh(esc)
    user_ids = {
        u
        for u in (esc.escalated_by_user_id, esc.assigned_clinician_user_id, esc.responded_by_user_id)
        if u
    }
    names = {
        p.id: (p.display_name or p.email or "")
        for p in db.scalars(select(ProfileRow).where(ProfileRow.id.in_(user_ids))).all()
    }
    return _serialize_escalation(esc, names)
