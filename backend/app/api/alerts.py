from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from ..authorization.permissions import AuthorizationContext, bind_rls_context, require_permission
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
    context: AuthorizationContext = Depends(require_permission("alert.review")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    bind_rls_context(db, context, "alert.review")
    return assessment_service.list_assignable_members(db, context)


@router.post("/{alert_id}/review")
def review_alert(
    alert_id: str, payload: AlertReviewRequest,
    context: AuthorizationContext = Depends(require_permission("alert.review")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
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
