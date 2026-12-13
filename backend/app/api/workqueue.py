from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..authorization.permissions import AuthorizationContext, bind_rls_context, require_permission
from ..db.session import get_db
from ..services import workqueue_service

router = APIRouter(prefix="/workqueue", tags=["workqueue"])


@router.get("")
def list_workqueue(
    status: str | None = Query(default=None),
    severity: str | None = Query(default=None),
    issue_type: str | None = Query(default=None),
    assigned_to: str | None = Query(default=None),
    patient_id: str | None = Query(default=None),
    group_by: Literal["none", "rule", "patient", "issue_type"] = Query(default="none"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    context: AuthorizationContext = Depends(require_permission("alert.read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_context(db, context, "alert.read")
    return workqueue_service.get_workqueue(
        db,
        context,
        status=status,
        severity=severity,
        issue_type=issue_type,
        assigned_to=assigned_to,
        patient_id=patient_id,
        group_by=group_by,
        limit=limit,
        offset=offset,
    )
