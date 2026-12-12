from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..auth.dependencies import get_current_user
from ..auth.schemas import AuthenticatedUser
from ..db.models import (
    OrganizationMembershipRow,
    OrganizationRow,
    ProfileRow,
    RoleRow,
)
from ..db.session import get_db

router = APIRouter(prefix="/auth", tags=["authentication"])


@router.get("/me")
def get_or_create_profile(
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return the verified identity and provision its application profile once.

    Supabase Auth owns credentials and sessions; the application database owns
    the clinical profile and later organization memberships/permissions.
    """
    profile = db.scalar(select(ProfileRow).where(ProfileRow.id == str(user.id)))
    raw_name = user.user_metadata.get("display_name") or user.user_metadata.get("full_name")
    fallback_name = user.email.split("@")[0] if user.email else "Clinician"
    resolved_name = str(raw_name).strip()[:255] if raw_name else fallback_name[:255]
    if profile is None:
        profile = ProfileRow(
            id=str(user.id),
            display_name=resolved_name,
            email=user.email,
        )
        db.add(profile)
        try:
            db.commit()
            db.refresh(profile)
        except IntegrityError:
            # A concurrent first request may have provisioned this same user.
            db.rollback()
            profile = db.scalar(select(ProfileRow).where(ProfileRow.id == str(user.id)))
            if profile is None:
                raise
    elif raw_name and not profile.display_name:
        profile.display_name = resolved_name
        db.commit()
        db.refresh(profile)

    return {
        "id": str(user.id),
        "email": user.email,
        "display_name": profile.display_name,
        "status": profile.status,
        "is_active": profile.status == "active",
    }


@router.get("/organizations")
def list_my_organizations(
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """Return only active organizations the verified user actively belongs to."""
    profile = db.get(ProfileRow, str(user.id))
    if profile is None or profile.status != "active":
        return []
    rows = db.execute(
        select(OrganizationRow.id, OrganizationRow.name, OrganizationRow.slug, RoleRow.name)
        .join(OrganizationMembershipRow, OrganizationMembershipRow.organization_id == OrganizationRow.id)
        .join(RoleRow, RoleRow.id == OrganizationMembershipRow.role_id)
        .where(
            OrganizationMembershipRow.user_id == str(user.id),
            OrganizationMembershipRow.status == "active",
            OrganizationRow.status == "active",
        )
        .order_by(OrganizationRow.name)
    ).all()
    grouped: dict[str, dict[str, Any]] = {}
    for organization_id, name, slug, role_key in rows:
        item = grouped.setdefault(str(organization_id), {
            "id": str(organization_id), "name": name, "slug": slug, "roles": [],
        })
        if role_key and role_key not in item["roles"]:
            item["roles"].append(role_key)
    return list(grouped.values())
