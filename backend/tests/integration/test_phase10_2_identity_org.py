from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.auth import get_or_create_profile, list_my_organizations
from app.api.roles import MemberOnboardRequest, add_organization_member, list_organization_members
from app.auth.schemas import AuthenticatedUser
from app.authorization.permissions import load_authorization_context
from app.db.models import (
    Base,
    OrganizationMembershipRow,
    OrganizationRow,
    PermissionRow,
    ProfileRow,
    RolePermissionRow,
    RoleRow,
)


def _mem_db() -> Session:
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)()


def test_phase10_2_identity_org_membership_and_role_assignment() -> None:
    db = _mem_db()
    org_a_id, org_b_id = str(uuid4()), str(uuid4())
    admin_role_id, clin_role_id = str(uuid4()), str(uuid4())
    p_read_id, p_assign_id, p_pat_read_id = str(uuid4()), str(uuid4()), str(uuid4())
    admin_uid, second_uid = uuid4(), uuid4()

    db.add(OrganizationRow(id=org_a_id, name="MediSentry Demo Hospital", slug="demo-hosp", status="active"))
    db.add(OrganizationRow(id=org_b_id, name="Other Hospital", slug="other-hosp", status="active"))
    db.add(RoleRow(id=admin_role_id, name="organization_administrator", description="Admin"))
    db.add(RoleRow(id=clin_role_id, name="clinician", description="Clinician"))
    db.add(PermissionRow(id=p_read_id, code="membership.read", description="Read members"))
    db.add(PermissionRow(id=p_assign_id, code="membership.role.assign", description="Assign roles"))
    db.add(PermissionRow(id=p_pat_read_id, code="patient.read", description="Read patients"))
    db.flush()
    db.add(RolePermissionRow(role_id=admin_role_id, permission_id=p_read_id))
    db.add(RolePermissionRow(role_id=admin_role_id, permission_id=p_assign_id))
    db.add(RolePermissionRow(role_id=clin_role_id, permission_id=p_pat_read_id))
    db.commit()

    # 1. /auth/me provisions profile for authenticated users
    admin_user = AuthenticatedUser(id=admin_uid, email="admin@demo.org", role="authenticated", user_metadata={"display_name": "Admin User"})
    second_user = AuthenticatedUser(id=second_uid, email="doc@demo.org", role="authenticated", user_metadata={"display_name": "Dr Demo"})
    get_or_create_profile(user=admin_user, db=db)
    get_or_create_profile(user=second_user, db=db)

    # 2. Before membership, /auth/organizations returns []
    assert list_my_organizations(user=admin_user, db=db) == []

    # 3. Grant organization_administrator in Org A
    db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_a_id, user_id=str(admin_uid), role_id=admin_role_id, status="active"))
    db.commit()

    orgs = list_my_organizations(user=admin_user, db=db)
    assert len(orgs) == 1
    assert orgs[0]["name"] == "MediSentry Demo Hospital"
    assert orgs[0]["roles"] == ["organization_administrator"]
    assert set(orgs[0]["permissions"]) == {"membership.read", "membership.role.assign"}

    # 4. Admin adds second user by email with clinician role in Org A
    admin_ctx = load_authorization_context(db, admin_uid, UUID(org_a_id))
    add_organization_member(payload=MemberOnboardRequest(email="doc@demo.org", role_key="clinician"), context=admin_ctx, db=db)

    members = list_organization_members(context=admin_ctx, db=db)
    assert len(members) == 2
    second_member = next(m for m in members if m["user_id"] == str(second_uid))
    assert second_member["roles"] == ["clinician"]

    # 5. Org B context is isolated (no membership -> 403)
    with pytest.raises(HTTPException) as exc_info:
        load_authorization_context(db, admin_uid, UUID(org_b_id))
    assert exc_info.value.status_code == 403
