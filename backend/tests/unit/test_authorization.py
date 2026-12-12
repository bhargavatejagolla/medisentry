from __future__ import annotations

from collections.abc import Iterator
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.authorization.permissions import load_authorization_context
from app.authorization.role_service import assign_role
from app.db.models import (
    AuditEventRow,
    Base,
    OrganizationMembershipRow,
    OrganizationRow,
    PermissionRow,
    ProfileRow,
    RolePermissionRow,
    RoleRow,
)


@pytest.fixture
def db() -> Iterator[Session]:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    session = Session(engine)
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def setup_membership(
    db: Session, role_key: str, permission_keys: list[str]
) -> tuple[str, str, OrganizationMembershipRow]:
    user_id, org_id = str(uuid4()), str(uuid4())
    profile = ProfileRow(id=user_id, display_name="Test User", status="active")
    org = OrganizationRow(id=org_id, name="Test Clinic", slug=f"clinic-{org_id[:8]}")
    role = RoleRow(name=role_key, description=role_key)
    db.add_all([profile, org, role])
    db.flush()
    membership = OrganizationMembershipRow(
        organization_id=org_id, user_id=user_id, role_id=role.id, status="active"
    )
    db.add(membership)
    for key in permission_keys:
        permission = PermissionRow(code=key, description=key)
        db.add(permission)
        db.flush()
        db.add(RolePermissionRow(role_id=role.id, permission_id=permission.id))
    db.commit()
    return user_id, org_id, membership


def test_clinician_gets_only_assigned_permissions(db: Session) -> None:
    user_id, org_id, _ = setup_membership(
        db, "clinician", ["patient.read", "assessment.run"]
    )
    context = load_authorization_context(db, UUID(user_id), UUID(org_id))
    assert context.permissions == frozenset({"patient.read", "assessment.run"})
    assert "alert.review" not in context.permissions


def test_membership_is_organization_scoped(db: Session) -> None:
    user_id, org_id, _ = setup_membership(db, "clinician", ["patient.read"])
    with pytest.raises(HTTPException) as error:
        load_authorization_context(db, UUID(user_id), uuid4())
    assert error.value.status_code == 403


def test_inactive_profile_cannot_authorize(db: Session) -> None:
    user_id, org_id, _ = setup_membership(db, "clinician", ["patient.read"])
    profile = db.get(ProfileRow, user_id)
    assert profile is not None
    profile.status = "suspended"
    db.commit()
    with pytest.raises(HTTPException) as error:
        load_authorization_context(db, UUID(user_id), UUID(org_id))
    assert error.value.status_code == 403


def test_org_admin_cannot_assign_admin_or_platform_role(db: Session) -> None:
    admin_id, org_id, _ = setup_membership(db, "organization_administrator", ["membership.role.assign"])
    target_id = str(uuid4())
    reviewer_role = RoleRow(name="reviewer", description="Reviewer")
    db.add_all([ProfileRow(id=target_id, display_name="Target User", status="active"), reviewer_role])
    db.flush()
    target_membership = OrganizationMembershipRow(
        organization_id=org_id, user_id=target_id, role_id=reviewer_role.id, status="active"
    )
    db.add(target_membership)
    db.commit()
    context = load_authorization_context(db, UUID(admin_id), UUID(org_id))
    with pytest.raises(HTTPException) as error:
        assign_role(db, context, UUID(target_id), "organization_administrator")
    assert error.value.status_code == 403


def test_role_assignment_is_audited(db: Session) -> None:
    admin_id, org_id, _ = setup_membership(
        db, "organization_administrator", ["membership.role.assign"]
    )
    target_id = str(uuid4())
    reviewer_role = RoleRow(name="reviewer", description="Reviewer")
    clinician_role = RoleRow(name="clinician", description="Clinician")
    db.add_all([
        ProfileRow(id=target_id, display_name="Target User", status="active"),
        reviewer_role,
        clinician_role,
    ])
    db.flush()
    target_membership = OrganizationMembershipRow(
        organization_id=org_id, user_id=target_id, role_id=reviewer_role.id, status="active"
    )
    db.add(target_membership)
    db.commit()
    context = load_authorization_context(db, UUID(admin_id), UUID(org_id))

    assign_role(db, context, UUID(target_id), "clinician")

    db.refresh(target_membership)
    assert target_membership.role_id == clinician_role.id
    audit = db.query(AuditEventRow).filter_by(
        organization_id=org_id, action="permission_change", target_id=target_membership.id
    ).first()
    assert audit is not None
