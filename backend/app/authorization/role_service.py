from __future__ import annotations

import json
from typing import Any
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import (
    AuditEventRow,
    OrganizationMembershipRow,
    PermissionRow,
    ProfileRow,
    RolePermissionRow,
    RoleRow,
)
from .catalogue import PERMISSION_METADATA, ROLE_CATALOGUE_META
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


def _serialize_role_metadata(role: RoleRow) -> dict[str, Any]:
    meta = ROLE_CATALOGUE_META.get(role.name)
    assignable = role.name in ASSIGNABLE_ROLE_KEYS
    return {
        "key": role.name,
        "name": meta.display_name if meta else role.name.replace("_", " ").title(),
        "description": role.description or (meta.description if meta else ""),
        "category": meta.category if meta else "Unclassified",
        "audience": meta.audience if meta else "staff",
        "assignable": assignable,
        "reserved": not assignable,
    }


def list_role_catalogue(
    db: Session,
    *,
    include_reserved: bool = False,
    include_platform: bool = False,
) -> list[dict[str, Any]]:
    stmt = select(RoleRow).order_by(RoleRow.name)
    if not include_reserved:
        stmt = stmt.where(RoleRow.name.in_(ASSIGNABLE_ROLE_KEYS))
    roles = db.scalars(stmt).all()
    items: list[dict[str, Any]] = []
    for role in roles:
        if role.name == "platform_administrator" and not include_platform:
            continue
        items.append(_serialize_role_metadata(role))
    return items


def list_assignable_roles(db: Session) -> list[dict[str, Any]]:
    return list_role_catalogue(db, include_reserved=False, include_platform=False)


def get_role_permissions_detail(
    db: Session,
    context: AuthorizationContext,
    role_key: str,
) -> dict[str, Any]:
    """Return PostgreSQL-backed effective role permissions enriched with canonical metadata."""
    clean_key = role_key.strip()
    if clean_key == "platform_administrator" and "platform.manage" not in context.permissions:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Platform role inspection requires platform.manage permission",
        )

    role = db.scalar(select(RoleRow).where(RoleRow.name == clean_key))
    if role is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Role not found")

    all_permissions = db.scalars(select(PermissionRow).order_by(PermissionRow.code)).all()
    granted_perm_ids = {
        str(pid)
        for pid in db.scalars(
            select(RolePermissionRow.permission_id).where(RolePermissionRow.role_id == role.id)
        ).all()
    }

    permission_items: list[dict[str, Any]] = []
    effective_granted = 0
    critical_count = 0
    high_or_critical_count = 0
    sensitive_count = 0
    unclassified_count = 0

    for perm in all_permissions:
        granted = str(perm.id) in granted_perm_ids
        meta = PERMISSION_METADATA.get(perm.code)
        classified = meta is not None
        if not classified:
            unclassified_count += 1

        risk_level = meta.risk_level if meta else "medium"
        protected = meta.protected if meta else True
        category = meta.category if meta else "Unclassified"
        intended_action = meta.intended_action if meta else "unknown"
        api_areas = list(meta.api_areas) if meta else []
        description = (perm.description or "").strip() or (meta.description if meta else "")

        if granted:
            effective_granted += 1
            if risk_level == "critical":
                critical_count += 1
            if risk_level in ("critical", "high"):
                high_or_critical_count += 1
            if protected:
                sensitive_count += 1

        permission_items.append(
            {
                "key": perm.code,
                "description": description,
                "category": category,
                "risk_level": risk_level,
                "protected": protected,
                "intended_action": intended_action,
                "api_areas": api_areas,
                "granted": granted,
                "active_in_registry": True,
                "classified": classified,
            }
        )

    total_registered = len(permission_items)
    return {
        "role": _serialize_role_metadata(role),
        "permissions": permission_items,
        "summary": {
            "total_registered_permissions": total_registered,
            "effective_granted_permissions": effective_granted,
            "ungranted_permissions": total_registered - effective_granted,
            "critical_risk_permission_count": critical_count,
            "high_risk_permission_count": high_or_critical_count,
            "sensitive_permission_count": sensitive_count,
            "unclassified_permission_count": unclassified_count,
        },
        "source_of_truth": "postgresql",
        "scope": "global_role_template",
    }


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
