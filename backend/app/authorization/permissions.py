from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from ..auth.dependencies import get_current_user
from ..auth.schemas import AuthenticatedUser
from ..db.models import (
    OrganizationMembershipRow,
    OrganizationRow,
    PermissionRow,
    ProfileRow,
    RolePermissionRow,
    RoleRow,
)
from ..db.session import get_db


@dataclass(frozen=True)
class AuthorizationContext:
    user_id: UUID
    organization_id: UUID
    membership_id: UUID
    permissions: frozenset[str]
    role_keys: frozenset[str]


def bind_rls_context(db: Session, context: AuthorizationContext, permission_key: str) -> None:
    """Bind caller identity to the current PostgreSQL transaction for RLS."""
    if db.bind is not None and db.bind.dialect.name != "postgresql":
        return
    db.execute(
        text(
            "SELECT set_config('app.user_id', :user_id, true), "
            "set_config('app.organization_id', :organization_id, true), "
            "set_config('app.permission', :permission, true)"
        ),
        {
            "user_id": str(context.user_id),
            "organization_id": str(context.organization_id),
            "permission": permission_key,
        },
    )


def bind_rls_identity(db: Session, user_id: UUID) -> None:
    """Set the authenticated subject for profile and membership bootstrap queries."""
    if db.bind is not None and db.bind.dialect.name != "postgresql":
        return
    db.execute(
        text("SELECT set_config('app.user_id', :user_id, true)"),
        {"user_id": str(user_id)},
    )


def load_authorization_context(
    db: Session, user_id: UUID, organization_id: UUID
) -> AuthorizationContext:
    profile = db.get(ProfileRow, str(user_id))
    if profile is None or profile.status != "active":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Application profile is inactive")

    membership = db.scalar(
        select(OrganizationMembershipRow)
        .join(OrganizationRow, OrganizationRow.id == OrganizationMembershipRow.organization_id)
        .where(
            OrganizationMembershipRow.user_id == str(user_id),
            OrganizationMembershipRow.organization_id == str(organization_id),
            OrganizationMembershipRow.status == "active",
            OrganizationRow.status == "active",
        )
    )
    if membership is None:
        # Do not disclose whether the organization or membership exists.
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Active organization membership required")

    rows = db.execute(
        select(RoleRow.name, PermissionRow.code)
        .join(RolePermissionRow, RolePermissionRow.role_id == RoleRow.id)
        .join(PermissionRow, PermissionRow.id == RolePermissionRow.permission_id)
        .where(RoleRow.id == membership.role_id)
    ).all()
    role_keys = frozenset(row[0] for row in rows)
    permissions = frozenset(row[1] for row in rows)
    return AuthorizationContext(
        user_id=user_id,
        organization_id=organization_id,
        membership_id=UUID(membership.id),
        permissions=permissions,
        role_keys=role_keys,
    )


def require_permission(permission_key: str) -> Callable[..., AuthorizationContext]:
    """Build a dependency that checks an active org membership and permission."""

    def dependency(
        user: AuthenticatedUser = Depends(get_current_user),
        db: Session = Depends(get_db),
        organization_id: UUID | None = Header(default=None, alias="X-Organization-ID"),
    ) -> AuthorizationContext:
        if organization_id is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="X-Organization-ID header is required",
            )
        if db.bind is not None and db.bind.dialect.name == "postgresql":
            db.execute(
                text(
                    "SELECT set_config('app.user_id', :user_id, true), "
                    "set_config('app.organization_id', :organization_id, true), "
                    "set_config('app.permission', :permission, true)"
                ),
                {
                    "user_id": str(user.id),
                    "organization_id": str(organization_id),
                    "permission": permission_key,
                },
            )
        context = load_authorization_context(db, user.id, organization_id)
        if permission_key not in context.permissions:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permission")
        return context

    dependency.__name__ = f"require_{permission_key.replace('.', '_')}"
    return dependency


def require_any_permission(*permission_keys: str) -> Callable[..., AuthorizationContext]:
    if not permission_keys:
        raise ValueError("At least one permission key is required")

    def dependency(
        user: AuthenticatedUser = Depends(get_current_user),
        db: Session = Depends(get_db),
        organization_id: UUID | None = Header(default=None, alias="X-Organization-ID"),
    ) -> AuthorizationContext:
        if organization_id is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="X-Organization-ID header is required",
            )
        if db.bind is not None and db.bind.dialect.name == "postgresql":
            db.execute(
                text(
                    "SELECT set_config('app.user_id', :user_id, true), "
                    "set_config('app.organization_id', :organization_id, true), "
                    "set_config('app.permission', :permission, true)"
                ),
                {
                    "user_id": str(user.id),
                    "organization_id": str(organization_id),
                    "permission": permission_keys[0],
                },
            )
        context = load_authorization_context(db, user.id, organization_id)
        if not any(key in context.permissions for key in permission_keys):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permission")
        return context

    dependency.__name__ = "require_any_" + "_".join(k.replace(".", "_") for k in permission_keys)
    return dependency
