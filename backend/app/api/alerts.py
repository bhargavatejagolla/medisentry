from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from ..authorization.permissions import AuthorizationContext, require_permission
from ..db.session import get_db
from ..services import assessment_service

router = APIRouter(prefix="/alerts", tags=["alerts"])


class AlertReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["acknowledge", "escalate", "dismiss", "resolve", "reopen"]
    reason: str | None = None
    note: str | None = None
    expected_version: int | None = None


@router.post("/{alert_id}/review")
def review_alert(
    alert_id: str, payload: AlertReviewRequest,
    context: AuthorizationContext = Depends(require_permission("alert.review")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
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


@router.get("/{alert_id}/reviews")
def list_alert_reviews(
    alert_id: str,
    context: AuthorizationContext = Depends(require_permission("alert.read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    reviews = assessment_service.get_alert_review_history(db, alert_id, context)
    if reviews is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    return reviews
