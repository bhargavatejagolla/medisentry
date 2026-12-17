from __future__ import annotations

import json
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import (
    AuditEventRow,
    OrganizationMembershipRow,
    ProfileRow,
    RoleRow,
)
from .permissions import AuthorizationContext

# Organization administrators may manage day-to-day staff, but cannot grant
# administrator privileges or change the permission catalogue.
ASSIGNABLE_ROLE_KEYS = frozenset({
    "clinician",
    "reviewer",
    "pharmacist",
    "intake_staff",
    "governance_reviewer",
    "auditor",
})


def list_assignable_roles(db: Session) -> list[dict[str, str]]:
    roles = db.scalars(
        select(RoleRow).where(RoleRow.name.in_(ASSIGNABLE_ROLE_KEYS)).order_by(RoleRow.name)
    ).all()
    return [
        {"key": role.name, "name": role.name.replace("_", " ").title(), "description": role.description or ""}
        for role in roles
    ]


def onboard_member_by_email(
    db: Session,
    context: AuthorizationContext,
    email: str,
    role_key: str,
) -> dict[str, str]:
    """Add an existing authenticated MediSentry profile to the organization with an explicit role."""
    if role_key not in ASSIGNABLE_ROLE_KEYS:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This role requires a separate privileged provisioning process",
        )
    profile = db.scalar(select(ProfileRow).where(ProfileRow.email == email.strip().lower(), ProfileRow.status == "active"))
    if profile is None:
        raise HTTPException(status_code=404, detail="No active user profile found for that email; user must sign in once first.")
    role = db.scalar(select(RoleRow).where(RoleRow.name == role_key))
    if role is None:
        raise HTTPException(status_code=500, detail="Role catalogue is not installed")
    membership = db.scalar(
        select(OrganizationMembershipRow).where(
            OrganizationMembershipRow.organization_id == str(context.organization_id),
            OrganizationMembershipRow.user_id == profile.id,
        )
    )
    if membership is None:
        membership = OrganizationMembershipRow(
            organization_id=str(context.organization_id),
            user_id=profile.id,
            role_id=role.id,
            status="active",
        )
        db.add(membership)
        db.flush()
    else:
        membership.role_id = role.id
        membership.status = "active"
    db.add(
        AuditEventRow(
            organization_id=str(context.organization_id),
            actor_user_id=str(context.user_id),
            action="permission_change",
            target_type="organization_membership",
            target_id=membership.id,
            details_json=json.dumps({
                "operation": "onboard_member",
                "role_key": role_key,
                "target_user_id": profile.id,
                "email": profile.email,
            }),
        )
    )
    db.commit()
    return {"user_id": profile.id, "email": profile.email or "", "role_key": role_key, "status": "active"}


def update_membership_status(
    db: Session,
    context: AuthorizationContext,
    target_user_id: UUID,
    new_status: str,
) -> dict[str, str]:
    """Suspend or reactivate an organization membership (cannot suspend self)."""
    if new_status not in ("active", "suspended"):
        raise HTTPException(status_code=400, detail="Status must be 'active' or 'suspended'")
    if str(target_user_id) == str(context.user_id) and new_status == "suspended":
        raise HTTPException(status_code=400, detail="Administrators cannot suspend their own active membership")
    memberships = db.scalars(
        select(OrganizationMembershipRow).where(
            OrganizationMembershipRow.organization_id == str(context.organization_id),
            OrganizationMembershipRow.user_id == str(target_user_id),
            OrganizationMembershipRow.status != "revoked",
        )
    ).all()
    if not memberships:
        raise HTTPException(status_code=404, detail="Active or suspended target membership not found")
    for m in memberships:
        m.status = new_status
    db.add(
        AuditEventRow(
            organization_id=str(context.organization_id),
            actor_user_id=str(context.user_id),
            action="permission_change",
            target_type="organization_membership",
            target_id=memberships[0].id,
            details_json=json.dumps({
                "operation": "status_change",
                "new_status": new_status,
                "target_user_id": str(target_user_id),
            }),
        )
    )
    db.commit()
    return {"user_id": str(target_user_id), "status": new_status}


def assign_role(
    db: Session,
    context: AuthorizationContext,
    target_user_id: UUID,
    role_key: str,
) -> None:
    if role_key not in ASSIGNABLE_ROLE_KEYS:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This role requires a separate privileged provisioning process",
        )
    target_membership = db.scalar(
        select(OrganizationMembershipRow).where(
            OrganizationMembershipRow.organization_id == str(context.organization_id),
            OrganizationMembershipRow.user_id == str(target_user_id),
            OrganizationMembershipRow.status == "active",
        )
    )
    if target_membership is None:
        raise HTTPException(status_code=404, detail="Active target membership not found")
    role = db.scalar(select(RoleRow).where(RoleRow.name == role_key))
    if role is None:
        raise HTTPException(status_code=500, detail="Role catalogue is not installed")
    if target_membership.role_id == role.id:
        return
    previous_role_id = target_membership.role_id
    target_membership.role_id = role.id
    db.add(
        AuditEventRow(
            organization_id=str(context.organization_id),
            actor_user_id=str(context.user_id),
            action="permission_change",
            target_type="organization_membership",
            target_id=target_membership.id,
            details_json=json.dumps({
                "operation": "assign",
                "role_key": role_key,
                "previous_role_id": str(previous_role_id),
                "target_user_id": str(target_user_id),
            }),
        )
    )
    db.commit()


def revoke_role(
    db: Session,
    context: AuthorizationContext,
    target_user_id: UUID,
    role_key: str,
) -> None:
    if role_key not in ASSIGNABLE_ROLE_KEYS:
        raise HTTPException(status_code=403, detail="This role cannot be revoked through this endpoint")
    target_membership = db.scalar(
        select(OrganizationMembershipRow).where(
            OrganizationMembershipRow.organization_id == str(context.organization_id),
            OrganizationMembershipRow.user_id == str(target_user_id),
            OrganizationMembershipRow.status == "active",
        )
    )
    if target_membership is None:
        raise HTTPException(status_code=404, detail="Active target membership not found")
    role = db.scalar(select(RoleRow).where(RoleRow.name == role_key))
    if role is None:
        raise HTTPException(status_code=404, detail="Role not found")
    if target_membership.role_id != role.id:
        return
    target_membership.status = "revoked"
    db.add(
        AuditEventRow(
            organization_id=str(context.organization_id),
            actor_user_id=str(context.user_id),
            action="permission_change",
            target_type="organization_membership",
            target_id=target_membership.id,
            details_json=json.dumps({
                "operation": "revoke",
                "role_key": role_key,
                "target_user_id": str(target_user_id),
            }),
        )
    )
    db.commit()
