from __future__ import annotations

from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..audit.service import record_event
from ..auth.dependencies import get_current_user
from ..auth.schemas import AuthenticatedUser
from ..authorization.permissions import bind_rls_identity
from ..db.models import (
    OrganizationMembershipRow,
    OrganizationRow,
    PatientUserLinkRow,
    PermissionRow,
    ProfileRow,
    RolePermissionRow,
    RoleRow,
)
from ..db.session import get_db

router = APIRouter(prefix="/auth", tags=["authentication"])


class AuthAuditRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event: Literal["login", "logout"]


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
        select(OrganizationRow.id, OrganizationRow.name, OrganizationRow.slug, RoleRow.id, RoleRow.name)
        .join(OrganizationMembershipRow, OrganizationMembershipRow.organization_id == OrganizationRow.id)
        .join(RoleRow, RoleRow.id == OrganizationMembershipRow.role_id)
        .where(
            OrganizationMembershipRow.user_id == str(user.id),
            OrganizationMembershipRow.status == "active",
            OrganizationRow.status == "active",
        )
        .order_by(OrganizationRow.name)
    ).all()
    role_ids = {str(rid) for _, _, _, rid, _ in rows if rid}
    perms_by_role: dict[str, list[str]] = {}
    if role_ids:
        perm_rows = db.execute(
            select(RolePermissionRow.role_id, PermissionRow.code)
            .join(PermissionRow, PermissionRow.id == RolePermissionRow.permission_id)
            .where(RolePermissionRow.role_id.in_(role_ids))
        ).all()
        for rid, pkey in perm_rows:
            perms_by_role.setdefault(str(rid), []).append(pkey)

    grouped: dict[str, dict[str, Any]] = {}
    for organization_id, name, slug, role_id, role_key in rows:
        item = grouped.setdefault(str(organization_id), {
            "id": str(organization_id), "name": name, "slug": slug, "roles": [], "permissions": [],
        })
        if role_key and role_key not in item["roles"]:
            item["roles"].append(role_key)
        for pkey in perms_by_role.get(str(role_id), []):
            if pkey not in item["permissions"]:
                item["permissions"].append(pkey)
    for item in grouped.values():
        item["permissions"].sort()

    # Also include organizations where the user has a verified Patient-role link
    patient_orgs = db.execute(
        select(OrganizationRow.id, OrganizationRow.name, OrganizationRow.slug)
        .join(PatientUserLinkRow, PatientUserLinkRow.organization_id == OrganizationRow.id)
        .where(
            PatientUserLinkRow.user_id == str(user.id),
            PatientUserLinkRow.verification_status == "verified",
            PatientUserLinkRow.revoked_at.is_(None),
            OrganizationRow.status == "active",
        )
    ).all()
    for oid, name, slug in patient_orgs:
        item = grouped.setdefault(
            str(oid),
            {"id": str(oid), "name": name, "slug": slug, "roles": [], "permissions": []},
        )
        if "patient" not in item["roles"]:
            item["roles"].append("patient")
        for pkey in ("patient.own.read", "patient.own.document.upload", "patient.own.correction.request"):
            if pkey not in item["permissions"]:
                item["permissions"].append(pkey)
        item["permissions"].sort()

    return list(grouped.values())


@router.post("/events", status_code=202)
def record_auth_event(
    payload: AuthAuditRequest,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
    x_organization_id: UUID | None = Header(default=None, alias="X-Organization-ID"),
) -> dict[str, str]:
    """Record client-confirmed Supabase login/logout events; identity comes from JWT."""
    bind_rls_identity(db, user.id)
    profile = db.get(ProfileRow, str(user.id))
    if profile is None or profile.status != "active":
        raise HTTPException(status_code=403, detail="Active application profile required")
    organization_id = None
    if x_organization_id:
        membership = db.scalar(
            select(OrganizationMembershipRow).where(
                OrganizationMembershipRow.user_id == str(user.id),
                OrganizationMembershipRow.organization_id == str(x_organization_id),
                OrganizationMembershipRow.status == "active",
            )
        )
        if membership is None:
            raise HTTPException(status_code=403, detail="Active organization membership required")
        organization_id = str(x_organization_id)
        if db.bind is not None and db.bind.dialect.name == "postgresql":
            db.execute(
                text("SELECT set_config('app.organization_id', :organization_id, true)"),
                {"organization_id": organization_id},
            )
    record_event(
        db,
        action=payload.event,
        target_type="auth_session",
        target_id=str(user.session_id) if user.session_id else None,
        actor_id=str(user.id),
        organization_id=organization_id,
        request_id=request.headers.get("x-request-id"),
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    db.commit()
    return {"status": "recorded"}
