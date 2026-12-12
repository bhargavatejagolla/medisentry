from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from ..authorization.permissions import AuthorizationContext, require_permission
from ..authorization.role_service import assign_role, list_assignable_roles, revoke_role
from ..db.session import get_db

router = APIRouter(prefix="/roles", tags=["authorization"])


class RoleAssignmentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role_key: str


@router.get("/catalogue")
def get_role_catalogue(
    _context: AuthorizationContext = Depends(require_permission("membership.read")),
    db: Session = Depends(get_db),
) -> list[dict[str, str]]:
    return list_assignable_roles(db)


@router.post("/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def add_member_role(
    user_id: UUID,
    payload: RoleAssignmentRequest,
    context: AuthorizationContext = Depends(require_permission("membership.role.assign")),
    db: Session = Depends(get_db),
) -> None:
    assign_role(db, context, user_id, payload.role_key)


@router.delete("/members/{user_id}/{role_key}", status_code=status.HTTP_204_NO_CONTENT)
def remove_member_role(
    user_id: UUID,
    role_key: str,
    context: AuthorizationContext = Depends(require_permission("membership.role.assign")),
    db: Session = Depends(get_db),
) -> None:
    revoke_role(db, context, user_id, role_key)
