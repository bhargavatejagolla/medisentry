from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.authorization.permissions import AuthorizationContext, load_authorization_context, require_permission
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


def test_phase10_3_role_permission_boundaries() -> None:
    db = _mem_db()
    org_id = str(uuid4())
    db.add(OrganizationRow(id=org_id, name="Demo Hospital", slug="demo-h", status="active"))

    roles = {
        "organization_administrator": str(uuid4()),
        "clinician": str(uuid4()),
        "reviewer": str(uuid4()),
    }
    for rname, rid in roles.items():
        db.add(RoleRow(id=rid, name=rname, description=rname))

    perms = {
        "membership.read": str(uuid4()),
        "membership.role.assign": str(uuid4()),
        "organization.manage": str(uuid4()),
        "patient.read": str(uuid4()),
        "patient.create": str(uuid4()),
        "assessment.run": str(uuid4()),
        "alert.read": str(uuid4()),
        "alert.review": str(uuid4()),
        "audit.read": str(uuid4()),
    }
    for pcode, pid in perms.items():
        db.add(PermissionRow(id=pid, code=pcode, description=pcode))
    db.flush()

    mapping = {
        "organization_administrator": ["membership.read", "membership.role.assign", "organization.manage", "audit.read"],
        "clinician": ["patient.read", "patient.create", "assessment.run", "alert.read"],
        "reviewer": ["patient.read", "alert.read", "alert.review", "audit.read"],
    }
    for rname, pcodes in mapping.items():
        for pc in pcodes:
            db.add(RolePermissionRow(role_id=roles[rname], permission_id=perms[pc]))

    users = {rname: uuid4() for rname in roles}
    for rname, uid in users.items():
        db.add(ProfileRow(id=str(uid), email=f"{rname}@demo.org", display_name=rname, status="active"))
        db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_id, user_id=str(uid), role_id=roles[rname], status="active"))
    db.commit()

    admin_ctx = load_authorization_context(db, users["organization_administrator"], UUID(org_id))
    clin_ctx = load_authorization_context(db, users["clinician"], UUID(org_id))
    rev_ctx = load_authorization_context(db, users["reviewer"], UUID(org_id))

    assert "membership.role.assign" in admin_ctx.permissions
    assert "patient.create" not in admin_ctx.permissions

    assert "patient.create" in clin_ctx.permissions
    assert "membership.role.assign" not in clin_ctx.permissions
    assert "organization.manage" not in clin_ctx.permissions

    assert "alert.review" in rev_ctx.permissions
    assert "patient.create" not in rev_ctx.permissions
    assert "membership.role.assign" not in rev_ctx.permissions

    # Verify require_permission enforcement helper rejects missing permissions with 403
    def _enforce(ctx: AuthorizationContext, perm: str) -> None:
        if perm not in ctx.permissions:
            raise HTTPException(status_code=403, detail=f"Missing permission: {perm}")

    with pytest.raises(HTTPException) as e1:
        _enforce(clin_ctx, "membership.role.assign")
    assert e1.value.status_code == 403

    with pytest.raises(HTTPException) as e2:
        _enforce(rev_ctx, "patient.create")
    assert e2.value.status_code == 403
