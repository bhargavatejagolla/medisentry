from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..authorization.permissions import AuthorizationContext, require_permission
from ..db.session import get_db
from ..services import dashboard_service

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/summary")
def dashboard_summary(
    context: AuthorizationContext = Depends(require_permission("dashboard.read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return dashboard_service.get_dashboard_summary(db, context)
