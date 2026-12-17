from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..authorization.permissions import (
    AuthorizationContext,
    bind_rls_context,
    require_permission,
)
from ..db.models import AuditEventRow
from ..db.session import get_db

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("/events")
def list_audit_events(
    context: AuthorizationContext = Depends(require_permission("audit.read")),
    db: Session = Depends(get_db),
    limit: int = Query(default=50, ge=1, le=200),
    before_id: str | None = None,
) -> list[dict[str, Any]]:
    bind_rls_context(db, context, "audit.read")
    stmt = (
        select(AuditEventRow)
        .where(AuditEventRow.organization_id == str(context.organization_id))
        .order_by(AuditEventRow.occurred_at.desc(), AuditEventRow.id.desc())
        .limit(limit)
    )
    if before_id:
        cursor = db.get(AuditEventRow, before_id)
        if cursor is not None and cursor.organization_id == str(context.organization_id):
            stmt = stmt.where(AuditEventRow.occurred_at < cursor.occurred_at)
    rows = db.scalars(stmt).all()
    return [
        {
            "id": row.id,
            "actor_id": row.actor_user_id,
            "patient_id": row.patient_id,
            "action": row.action,
            "target_type": row.target_type,
            "target_id": row.target_id,
            "outcome": row.outcome,
            "created_at": row.occurred_at.isoformat() if row.occurred_at else None,
            "request_id": row.request_id,
            "details": row.details_json,
        }
        for row in rows
    ]
