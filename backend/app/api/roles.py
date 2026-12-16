from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..authorization.permissions import AuthorizationContext, require_permission
from ..authorization.role_service import (
    assign_role,
    list_assignable_roles,
    onboard_member_by_email,
    revoke_role,
    update_membership_status,
)
from ..db.models import OrganizationMembershipRow, PatientUserLinkRow, ProfileRow, RoleRow
from ..db.session import get_db

router = APIRouter(prefix="/roles", tags=["authorization"])


class RoleAssignmentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role_key: str


class MemberOnboardRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str
    role_key: str


class MembershipStatusRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: str


@router.get("/catalogue")
def get_role_catalogue(
    _context: AuthorizationContext = Depends(require_permission("membership.read")),
    db: Session = Depends(get_db),
) -> list[dict[str, str]]:
    return list_assignable_roles(db)


@router.get("/directory")
def list_all_registered_logins(
    context: AuthorizationContext = Depends(require_permission("membership.role.assign")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    profiles = db.scalars(
        select(ProfileRow).order_by(ProfileRow.display_name, ProfileRow.email)
    ).all()

    memberships = db.execute(
        select(OrganizationMembershipRow.user_id, RoleRow.name)
        .join(RoleRow, RoleRow.id == OrganizationMembershipRow.role_id)
        .where(
            OrganizationMembershipRow.organization_id == str(context.organization_id),
            OrganizationMembershipRow.status == "active",
        )
    ).all()
    roles_by_user: dict[str, list[str]] = {}
    for uid, role_name in memberships:
        if role_name:
            roles_by_user.setdefault(str(uid), []).append(role_name)

    links = db.scalars(
        select(PatientUserLinkRow).where(
            PatientUserLinkRow.organization_id == str(context.organization_id),
            PatientUserLinkRow.revoked_at.is_(None),
        )
    ).all()
    patient_links_by_user: dict[str, list[str]] = {}
    for link in links:
        patient_links_by_user.setdefault(str(link.user_id), []).append(str(link.patient_id))

    return [
        {
            "user_id": str(p.id),
            "email": p.email or "",
            "display_name": p.display_name or "",
            "status": p.status,
            "roles": sorted(set(roles_by_user.get(str(p.id), []))),
            "linked_patient_ids": patient_links_by_user.get(str(p.id), []),
        }
        for p in profiles
    ]


@router.get("/members")
def list_organization_members(
    context: AuthorizationContext = Depends(require_permission("membership.read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = db.execute(
        select(
            ProfileRow.id,
            ProfileRow.email,
            ProfileRow.display_name,
            OrganizationMembershipRow.status,
            RoleRow.name,
        )
        .join(OrganizationMembershipRow, OrganizationMembershipRow.user_id == ProfileRow.id)
        .join(RoleRow, RoleRow.id == OrganizationMembershipRow.role_id)
        .where(OrganizationMembershipRow.organization_id == str(context.organization_id))
        .order_by(ProfileRow.display_name, ProfileRow.email)
    ).all()
    grouped: dict[str, dict[str, Any]] = {}
    for uid, email, display_name, m_status, role_key in rows:
        item = grouped.setdefault(
            str(uid),
            {
                "user_id": str(uid),
                "email": email or "",
                "display_name": display_name or "",
                "status": m_status,
                "roles": [],
            },
        )
        if role_key and role_key not in item["roles"]:
            item["roles"].append(role_key)
    return list(grouped.values())


@router.post("/members", status_code=status.HTTP_201_CREATED)
def add_organization_member(
    payload: MemberOnboardRequest,
    context: AuthorizationContext = Depends(require_permission("membership.role.assign")),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    return onboard_member_by_email(db, context, payload.email, payload.role_key)


@router.post("/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def add_member_role(
    user_id: UUID,
    payload: RoleAssignmentRequest,
    context: AuthorizationContext = Depends(require_permission("membership.role.assign")),
    db: Session = Depends(get_db),
) -> None:
    assign_role(db, context, user_id, payload.role_key)


@router.patch("/members/{user_id}/status")
def patch_member_status(
    user_id: UUID,
    payload: MembershipStatusRequest,
    context: AuthorizationContext = Depends(require_permission("membership.role.assign")),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    return update_membership_status(db, context, user_id, payload.status)


@router.delete("/members/{user_id}/{role_key}", status_code=status.HTTP_204_NO_CONTENT)
def remove_member_role(
    user_id: UUID,
    role_key: str,
    context: AuthorizationContext = Depends(require_permission("membership.role.assign")),
    db: Session = Depends(get_db),
) -> None:
    revoke_role(db, context, user_id, role_key)
