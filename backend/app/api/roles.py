from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import exists, or_, select
from sqlalchemy.orm import Session

from ..auth.dependencies import get_current_user
from ..auth.schemas import AuthenticatedUser
from ..authorization.permissions import (
    AuthorizationContext,
    bind_rls_context,
    bind_rls_identity,
    require_permission,
)
from ..authorization.role_service import (
    assign_role,
    get_role_permissions_detail,
    list_role_catalogue,
    onboard_member_by_email,
    revoke_role,
    update_membership_status,
)
from ..db.models import (
    AuditEventRow,
    OperationalNotificationRow,
    OrganizationAccessRequestRow,
    OrganizationMembershipRow,
    PatientAccessRow,
    PatientIdentifierRow,
    PatientRow,
    PatientUserLinkRow,
    ProfileRow,
    RoleRow,
)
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


class AccessRequestDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    patient_id: str | None = Field(default=None, max_length=64)
    review_note: str | None = Field(default=None, max_length=500)


@router.get("/catalogue")
def get_role_catalogue(
    include_reserved: bool = False,
    context: AuthorizationContext = Depends(require_permission("membership.read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    bind_rls_context(db, context, "membership.read")
    return list_role_catalogue(
        db,
        include_reserved=include_reserved,
        include_platform="platform.manage" in context.permissions,
    )


@router.get("/catalogue/{role_key}/permissions")
def get_role_permissions(
    role_key: str,
    context: AuthorizationContext = Depends(require_permission("membership.read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_context(db, context, "membership.read")
    return get_role_permissions_detail(db, context, role_key)


@router.get("/directory")
def list_organization_directory(
    q: Annotated[str | None, Query(max_length=120)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
    context: AuthorizationContext = Depends(require_permission("membership.role.assign")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """Return organization-scoped directory profiles (never global platform profiles)."""
    bind_rls_context(db, context, "membership.role.assign")
    org_id = str(context.organization_id)

    has_org_membership = exists(
        select(OrganizationMembershipRow.id).where(
            OrganizationMembershipRow.organization_id == org_id,
            OrganizationMembershipRow.user_id == ProfileRow.id,
            OrganizationMembershipRow.status != "revoked",
        )
    )
    has_pending_request = exists(
        select(OrganizationAccessRequestRow.id).where(
            OrganizationAccessRequestRow.organization_id == org_id,
            OrganizationAccessRequestRow.requester_user_id == ProfileRow.id,
            OrganizationAccessRequestRow.status == "pending",
        )
    )
    has_verified_patient_link = exists(
        select(PatientUserLinkRow.id).where(
            PatientUserLinkRow.organization_id == org_id,
            PatientUserLinkRow.user_id == ProfileRow.id,
            PatientUserLinkRow.verification_status == "verified",
            PatientUserLinkRow.revoked_at.is_(None),
        )
    )

    stmt = select(ProfileRow).where(
        or_(has_org_membership, has_pending_request, has_verified_patient_link)
    )
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                ProfileRow.display_name.ilike(pattern),
                ProfileRow.email.ilike(pattern),
            )
        )
    profiles = db.scalars(
        stmt.order_by(ProfileRow.display_name, ProfileRow.email).offset(offset).limit(limit)
    ).all()

    memberships = db.execute(
        select(OrganizationMembershipRow.user_id, RoleRow.name)
        .join(RoleRow, RoleRow.id == OrganizationMembershipRow.role_id)
        .where(
            OrganizationMembershipRow.organization_id == org_id,
            OrganizationMembershipRow.status == "active",
        )
    ).all()
    roles_by_user: dict[str, list[str]] = {}
    for uid, role_name in memberships:
        if role_name:
            roles_by_user.setdefault(str(uid), []).append(role_name)

    links = db.scalars(
        select(PatientUserLinkRow).where(
            PatientUserLinkRow.organization_id == org_id,
            PatientUserLinkRow.verification_status == "verified",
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


list_all_registered_logins = list_organization_directory


@router.get("/members")
def list_organization_members(
    include_revoked: bool = False,
    context: AuthorizationContext = Depends(require_permission("membership.read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    bind_rls_context(db, context, "membership.read")
    stmt = (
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
    )
    if not include_revoked:
        stmt = stmt.where(OrganizationMembershipRow.status != "revoked")
    rows = db.execute(stmt.order_by(ProfileRow.display_name, ProfileRow.email)).all()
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
    bind_rls_context(db, context, "membership.role.assign")
    return onboard_member_by_email(db, context, payload.email, payload.role_key)


@router.post("/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def add_member_role(
    user_id: UUID,
    payload: RoleAssignmentRequest,
    context: AuthorizationContext = Depends(require_permission("membership.role.assign")),
    db: Session = Depends(get_db),
) -> None:
    bind_rls_context(db, context, "membership.role.assign")
    assign_role(db, context, user_id, payload.role_key)


@router.patch("/members/{user_id}/status")
def patch_member_status(
    user_id: UUID,
    payload: MembershipStatusRequest,
    context: AuthorizationContext = Depends(require_permission("membership.role.assign")),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    bind_rls_context(db, context, "membership.role.assign")
    return update_membership_status(db, context, user_id, payload.status)


@router.delete("/members/{user_id}/{role_key}", status_code=status.HTTP_204_NO_CONTENT)
def remove_member_role(
    user_id: UUID,
    role_key: str,
    context: AuthorizationContext = Depends(require_permission("membership.role.assign")),
    db: Session = Depends(get_db),
) -> None:
    bind_rls_context(db, context, "membership.role.assign")
    revoke_role(db, context, user_id, role_key)


@router.get("/access-requests")
def list_org_access_requests(
    context: AuthorizationContext = Depends(require_permission("membership.role.assign")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    bind_rls_context(db, context, "membership.role.assign")
    rows = db.execute(
        select(OrganizationAccessRequestRow, ProfileRow)
        .join(ProfileRow, ProfileRow.id == OrganizationAccessRequestRow.requester_user_id)
        .where(OrganizationAccessRequestRow.organization_id == str(context.organization_id))
        .order_by(OrganizationAccessRequestRow.created_at.desc())
    ).all()
    return [
        {
            "id": str(req.id),
            "organization_id": str(req.organization_id),
            "requester_user_id": str(req.requester_user_id),
            "requester_email": prof.email or "",
            "requester_name": prof.display_name or "",
            "request_type": req.request_type,
            "status": req.status,
            "patient_display_name": req.patient_display_name,
            "patient_dob": req.patient_dob,
            "note": req.note,
            "review_note": req.review_note,
            "created_at": req.created_at.isoformat() if req.created_at else None,
        }
        for req, prof in rows
    ]


@router.post("/access-requests/{request_id}/approve")
def approve_org_access_request(
    request_id: str,
    payload: AccessRequestDecision | None = None,
    context: AuthorizationContext = Depends(require_permission("membership.role.assign")),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    bind_rls_context(db, context, "membership.role.assign")
    req = db.scalar(
        select(OrganizationAccessRequestRow).where(
            OrganizationAccessRequestRow.id == request_id,
            OrganizationAccessRequestRow.organization_id == str(context.organization_id),
        )
    )
    if req is None:
        raise HTTPException(status_code=404, detail="Access request not found")
    if req.status != "pending":
        raise HTTPException(status_code=409, detail=f"Request is already {req.status}")

    now = datetime.now(UTC)
    if req.request_type == "staff_clinician":
        prof = db.get(ProfileRow, str(req.requester_user_id))
        if prof is None or not prof.email:
            raise HTTPException(status_code=404, detail="Requester profile email not found")
        onboard_member_by_email(db, context, prof.email, "clinician")
        notif_title = "Clinician access approved"
        notif_body = "Your clinician role is now active. Sign in or refresh to open the Clinician Workspace."
    elif req.request_type == "staff_pharmacist":
        prof = db.get(ProfileRow, str(req.requester_user_id))
        if prof is None or not prof.email:
            raise HTTPException(status_code=404, detail="Requester profile email not found")
        onboard_member_by_email(db, context, prof.email, "pharmacist")
        notif_title = "Pharmacist access approved"
        notif_body = "Your pharmacist role is now active. Sign in or refresh to open the Pharmacist Workspace."
    else:
        # patient_link: link to an existing patient_id if provided, otherwise create a new PatientRow
        target_patient_id = payload.patient_id if payload and payload.patient_id else None
        if target_patient_id:
            pat = db.scalar(
                select(PatientRow).where(
                    PatientRow.id == target_patient_id,
                    PatientRow.organization_id == str(context.organization_id),
                )
            )
            if pat is None:
                raise HTTPException(status_code=404, detail="Target patient record not found in this organization")
        else:
            profile = db.get(ProfileRow, str(req.requester_user_id))
            pat = PatientRow(
                id=str(uuid4()),
                organization_id=str(context.organization_id),
                created_by=str(context.user_id),
                display_name=req.patient_display_name or (profile.display_name if profile else None) or "Patient",
                date_of_birth=datetime.strptime(req.patient_dob, "%Y-%m-%d").date() if req.patient_dob else None,
            )
            db.add(pat)
            db.flush()

        existing_ident = db.scalar(
            select(PatientIdentifierRow.id).where(
                PatientIdentifierRow.patient_id == str(pat.id),
                PatientIdentifierRow.organization_id == str(context.organization_id),
            )
        )
        if existing_ident is None:
            db.add(
                PatientIdentifierRow(
                    organization_id=str(context.organization_id),
                    patient_id=str(pat.id),
                    identifier_type="mrn",
                    identifier_value=f"MS-{str(pat.id)[:8].upper()}",
                )
            )

        existing_access = db.scalar(
            select(PatientAccessRow.id).where(
                PatientAccessRow.organization_id == str(context.organization_id),
                PatientAccessRow.patient_id == str(pat.id),
                PatientAccessRow.user_id == str(context.user_id),
                PatientAccessRow.revoked_at.is_(None),
            )
        )
        if existing_access is None:
            db.add(
                PatientAccessRow(
                    organization_id=str(context.organization_id),
                    patient_id=str(pat.id),
                    user_id=str(context.user_id),
                    granted_by=str(context.user_id),
                    access_level="care_lead",
                )
            )
            db.flush()

        existing_link = db.scalar(
            select(PatientUserLinkRow).where(
                PatientUserLinkRow.patient_id == str(pat.id),
                PatientUserLinkRow.user_id == str(req.requester_user_id),
            )
        )
        if existing_link is None:
            db.add(
                PatientUserLinkRow(
                    id=str(uuid4()),
                    organization_id=str(context.organization_id),
                    patient_id=str(pat.id),
                    user_id=str(req.requester_user_id),
                    verification_status="verified",
                    verified_by=str(context.user_id),
                    verified_at=now,
                )
            )
        else:
            existing_link.verification_status = "verified"
            existing_link.verified_by = str(context.user_id)
            existing_link.verified_at = now
            existing_link.revoked_at = None
        notif_title = "Patient portal linked"
        notif_body = "Your patient record is verified and linked. Refresh to access your Patient Portal."

    req.status = "approved"
    req.reviewed_by = str(context.user_id)
    req.reviewed_at = now
    req.review_note = payload.review_note.strip() if payload and payload.review_note else None

    db.add(
        OperationalNotificationRow(
            id=str(uuid4()),
            organization_id=str(context.organization_id),
            recipient_user_id=str(req.requester_user_id),
            event_type="access_request_approved",
            title=notif_title,
            body=notif_body,
            resource_type="organization_access_request",
            resource_id=str(req.id),
        )
    )
    db.add(
        AuditEventRow(
            id=str(uuid4()),
            organization_id=str(context.organization_id),
            actor_user_id=str(context.user_id),
            action="access_request_approved",
            target_type="organization_access_request",
            target_id=str(req.id),
            outcome="success",
            details_json="{}",
        )
    )
    db.commit()
    return {"id": str(req.id), "status": req.status}


@router.post("/access-requests/{request_id}/reject")
def reject_org_access_request(
    request_id: str,
    payload: AccessRequestDecision | None = None,
    context: AuthorizationContext = Depends(require_permission("membership.role.assign")),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    bind_rls_context(db, context, "membership.role.assign")
    req = db.scalar(
        select(OrganizationAccessRequestRow).where(
            OrganizationAccessRequestRow.id == request_id,
            OrganizationAccessRequestRow.organization_id == str(context.organization_id),
        )
    )
    if req is None:
        raise HTTPException(status_code=404, detail="Access request not found")
    if req.status != "pending":
        raise HTTPException(status_code=409, detail=f"Request is already {req.status}")

    req.status = "rejected"
    req.reviewed_by = str(context.user_id)
    req.reviewed_at = datetime.now(UTC)
    req.review_note = payload.review_note.strip() if payload and payload.review_note else None

    db.add(
        OperationalNotificationRow(
            id=str(uuid4()),
            organization_id=str(context.organization_id),
            recipient_user_id=str(req.requester_user_id),
            event_type="access_request_rejected",
            title="Access request declined",
            body=req.review_note or "Your organization access request was not approved.",
            resource_type="organization_access_request",
            resource_id=str(req.id),
        )
    )
    db.add(
        AuditEventRow(
            id=str(uuid4()),
            organization_id=str(context.organization_id),
            actor_user_id=str(context.user_id),
            action="access_request_rejected",
            target_type="organization_access_request",
            target_id=str(req.id),
            outcome="success",
            details_json="{}",
        )
    )
    db.commit()
    return {"id": str(req.id), "status": req.status}


@router.get("/notifications")
def list_my_notifications(
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    bind_rls_identity(db, user.id)
    rows = db.scalars(
        select(OperationalNotificationRow)
        .where(OperationalNotificationRow.recipient_user_id == str(user.id))
        .order_by(OperationalNotificationRow.created_at.desc())
        .limit(30)
    ).all()
    return [
        {
            "id": str(n.id),
            "organization_id": str(n.organization_id),
            "event_type": n.event_type,
            "title": n.title,
            "body": n.body,
            "resource_type": n.resource_type,
            "resource_id": n.resource_id,
            "read": n.read_at is not None,
            "created_at": n.created_at.isoformat() if n.created_at else None,
        }
        for n in rows
    ]


@router.patch("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    bind_rls_identity(db, user.id)
    row = db.scalar(
        select(OperationalNotificationRow).where(
            OperationalNotificationRow.id == notification_id,
            OperationalNotificationRow.recipient_user_id == str(user.id),
        )
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Notification not found")
    if row.read_at is None:
        row.read_at = datetime.now(UTC)
        db.commit()
    return {"id": str(row.id), "status": "read"}


@router.post("/notifications/read-all")
def mark_all_notifications_read(
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    bind_rls_identity(db, user.id)
    rows = db.scalars(
        select(OperationalNotificationRow).where(
            OperationalNotificationRow.recipient_user_id == str(user.id),
            OperationalNotificationRow.read_at.is_(None),
        )
    ).all()
    now = datetime.now(UTC)
    for row in rows:
        row.read_at = now
    if rows:
        db.commit()
    return {"marked_read": len(rows)}
