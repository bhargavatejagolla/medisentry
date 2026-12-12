from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

from sqlalchemy.orm import Session

from ..db.models import AuditEventRow


def record_event(
    db: Session,
    *,
    action: str,
    target_type: str,
    target_id: str | None,
    actor_id: str | None,
    organization_id: str | None = None,
    patient_id: str | None = None,
    outcome: str = "success",
    details: dict[str, Any] | None = None,
    request_id: str | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> AuditEventRow:
    """Stage an append-only audit event in the caller's transaction."""
    payload = dict(details or {})
    if user_agent:
        payload.setdefault("user_agent", user_agent[:255])
    event = AuditEventRow(
        id=str(uuid4()),
        action=action,
        target_type=target_type,
        target_id=target_id,
        actor_user_id=actor_id,
        organization_id=organization_id,
        patient_id=patient_id,
        outcome=outcome,
        details_json=json.dumps(payload, separators=(",", ":"), sort_keys=True),
        request_id=request_id,
        ip_address=ip_address,
    )
    db.add(event)
    return event
