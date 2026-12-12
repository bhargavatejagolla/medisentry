from __future__ import annotations

import json
from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import ColumnElement, SQLColumnExpression, and_, exists, false, or_, select, true
from sqlalchemy.orm import Session

from ..db.models import (
    AuditEventRow,
    OrganizationMembershipRow,
    PatientAccessRow,
    PatientCareTeamRow,
    PatientRow,
)
from .permissions import AuthorizationContext, bind_rls_context


def _normalize_access_level(level: str) -> str:
    return "care_lead" if level == "manage" else level


def patient_access_exists(
    context: AuthorizationContext,
    patient_id: str | SQLColumnExpression[str],
    level: str = "read",
) -> ColumnElement[bool]:
    """SQL predicate for an active patient grant or active care-team assignment.

    Organization membership is mandatory even when a direct grant exists.
    No organization-wide implicit clinical access is granted to administrators.
    """
    membership = exists(
        select(1).where(
            OrganizationMembershipRow.user_id == str(context.user_id),
            OrganizationMembershipRow.organization_id == str(context.organization_id),
            OrganizationMembershipRow.status == "active",
        )
    )
    rank = {"read": 1, "write": 2, "care_lead": 3, "manage": 3}[level]
    grant_rank = {"read": 1, "write": 2, "care_lead": 3}
    allowed_levels = [key for key, value in grant_rank.items() if value >= rank]
    grant = exists(
        select(1).where(
            PatientAccessRow.organization_id == str(context.organization_id),
            PatientAccessRow.patient_id == patient_id,
            PatientAccessRow.user_id == str(context.user_id),
            PatientAccessRow.access_level.in_(allowed_levels),
            PatientAccessRow.revoked_at.is_(None),
        )
    )
    # Care-team assignment grants read access. Clinical roles grant write access;
    # reviewer assignments are read-only.
    care_roles = ("clinician", "attending_clinician", "pharmacist", "care_manager")
    care_level_filter: ColumnElement[bool]
    if rank == 2:
        care_level_filter = PatientCareTeamRow.role_label.in_(care_roles)
    elif rank == 1:
        care_level_filter = true()
    else:
        care_level_filter = false()

    care = exists(
        select(1).where(
            PatientCareTeamRow.organization_id == str(context.organization_id),
            PatientCareTeamRow.patient_id == patient_id,
            PatientCareTeamRow.user_id == str(context.user_id),
            PatientCareTeamRow.active.is_(True),
            care_level_filter,
        )
    )
    return and_(membership, or_(grant, care))


def require_patient_access(
    db: Session, context: AuthorizationContext, patient_id: str, level: str = "read"
) -> PatientRow:
    patient = db.scalar(
        select(PatientRow).where(
            PatientRow.id == patient_id,
            PatientRow.organization_id == str(context.organization_id),
            patient_access_exists(context, patient_id, level),
        )
    )
    if patient is None:
        # Deliberately indistinguishable for nonexistent and unauthorized patients.
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")
    return patient


def grant_patient_access(
    db: Session,
    context: AuthorizationContext,
    patient_id: str,
    target_user_id: UUID,
    access_level: str,
    reason: str | None = None,
) -> PatientAccessRow:
    if access_level not in {"read", "write", "manage", "care_lead"}:
        raise HTTPException(status_code=422, detail="Invalid access level")
    stored_level = _normalize_access_level(access_level)
    require_patient_access(db, context, patient_id, "manage")
    target_membership = db.scalar(
        select(OrganizationMembershipRow).where(
            OrganizationMembershipRow.user_id == str(target_user_id),
            OrganizationMembershipRow.organization_id == str(context.organization_id),
            OrganizationMembershipRow.status == "active",
        )
    )
    if target_membership is None:
        raise HTTPException(status_code=422, detail="Target user must be an active organization member")
    grant = db.scalar(
        select(PatientAccessRow).where(
            PatientAccessRow.organization_id == str(context.organization_id),
            PatientAccessRow.patient_id == patient_id,
            PatientAccessRow.user_id == str(target_user_id),
        )
    )
    now = datetime.now(UTC)
    if grant is None:
        grant = PatientAccessRow(
            organization_id=str(context.organization_id),
            patient_id=patient_id,
            user_id=str(target_user_id),
            granted_by=str(context.user_id),
            access_level=stored_level,
            granted_at=now,
            revoked_at=None,
        )
        db.add(grant)
        db.flush()
    else:
        grant.granted_by = str(context.user_id)
        grant.access_level = stored_level
        grant.granted_at = now
        grant.revoked_at = None
    db.add(
        AuditEventRow(
            organization_id=str(context.organization_id),
            patient_id=patient_id,
            actor_user_id=str(context.user_id),
            action="permission_change",
            target_type="patient_access",
            target_id=grant.id,
            details_json=json.dumps({
                "operation": "grant",
                "access_level": stored_level,
                "target_user_id": str(target_user_id),
                "reason": reason,
            }),
        )
    )
    db.commit()
    bind_rls_context(db, context, "patient.update")
    db.refresh(grant)
    return grant


def revoke_patient_access(
    db: Session, context: AuthorizationContext, patient_id: str, target_user_id: UUID
) -> None:
    require_patient_access(db, context, patient_id, "manage")
    grant = db.scalar(
        select(PatientAccessRow).where(
            PatientAccessRow.organization_id == str(context.organization_id),
            PatientAccessRow.patient_id == patient_id,
            PatientAccessRow.user_id == str(target_user_id),
            PatientAccessRow.revoked_at.is_(None),
        )
    )
    if grant is None:
        raise HTTPException(status_code=404, detail="Active patient access grant not found")
    grant.revoked_at = datetime.now(UTC)
    db.add(
        AuditEventRow(
            organization_id=str(context.organization_id),
            patient_id=patient_id,
            actor_user_id=str(context.user_id),
            action="permission_change",
            target_type="patient_access",
            target_id=grant.id,
            details_json=json.dumps({
                "operation": "revoke",
                "target_user_id": str(target_user_id),
            }),
        )
    )
    db.commit()
