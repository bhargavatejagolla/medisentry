from __future__ import annotations

from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.auth import list_my_organizations
from app.api.portal import (
    AccessRequestCreate,
    list_my_access_requests,
    list_onboarding_organizations,
    submit_access_request,
)
from app.api.roles import (
    approve_org_access_request,
    list_all_registered_logins,
    list_my_notifications,
    list_org_access_requests,
    mark_all_notifications_read,
    mark_notification_read,
)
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


def test_phase10_10_patient_onboarding_admin_notifications_and_staff_approval() -> None:
    db = _mem_db()
    org_id = str(uuid4())
    db.add(OrganizationRow(id=org_id, name="Chandrapuri Demo Hospital", slug="chandrapuri-10-10", status="active"))

    admin_role_id, clin_role_id = str(uuid4()), str(uuid4())
    db.add(RoleRow(id=admin_role_id, name="organization_administrator", description="admin"))
    db.add(RoleRow(id=clin_role_id, name="clinician", description="clinician"))

    perms = {
        p: str(uuid4())
        for p in ("membership.read", "membership.role.assign", "patient.read", "assessment.run")
    }
    for code, pid in perms.items():
        db.add(PermissionRow(id=pid, code=code, description=code))
    db.flush()

    for p in ("membership.read", "membership.role.assign"):
        db.add(RolePermissionRow(role_id=admin_role_id, permission_id=perms[p]))
    for p in ("patient.read", "assessment.run"):
        db.add(RolePermissionRow(role_id=clin_role_id, permission_id=perms[p]))

    admin_uid, pat_uid, doc_uid = uuid4(), uuid4(), uuid4()
    for uid, email, name in (
        (admin_uid, "admin@hosp.org", "Admin User"),
        (pat_uid, "newpatient@hosp.org", "New Patient"),
        (doc_uid, "newdoc@hosp.org", "Dr. Tony"),
    ):
        db.add(ProfileRow(id=str(uid), email=email, display_name=name, status="active"))

    db.add(OrganizationMembershipRow(
        id=str(uuid4()), organization_id=org_id, user_id=str(admin_uid), role_id=admin_role_id, status="active"
    ))
    db.commit()

    admin_user = AuthenticatedUser(id=admin_uid, email="admin@hosp.org", role="authenticated")
    pat_user = AuthenticatedUser(id=pat_uid, email="newpatient@hosp.org", role="authenticated")
    doc_user = AuthenticatedUser(id=doc_uid, email="newdoc@hosp.org", role="authenticated")
    admin_ctx = load_authorization_context(db, admin_uid, org_id)

    # 1. New user sees available organizations and starts with 0 memberships
    assert len(list_onboarding_organizations(_user=pat_user, db=db)) == 1
    assert list_my_organizations(user=pat_user, db=db) == []

    # 2. Patient submits patient_link request; Doctor submits staff_clinician request
    pat_req = submit_access_request(
        AccessRequestCreate(
            organization_id=org_id,
            request_type="patient_link",
            patient_display_name="New Patient",
            patient_dob="1990-05-12",
            note="Please link my record",
        ),
        user=pat_user,
        db=db,
    )
    doc_req = submit_access_request(
        AccessRequestCreate(
            organization_id=org_id,
            request_type="staff_clinician",
            note="Cardiology consultant",
        ),
        user=doc_user,
        db=db,
    )
    assert len(list_my_access_requests(user=pat_user, db=db)) == 1

    # 3. Admin receives 2 persistent notifications and sees both requests + all 3 registered logins
    admin_notifs = list_my_notifications(user=admin_user, db=db)
    assert len(admin_notifs) == 2
    assert all(not n["read"] for n in admin_notifs)

    directory = list_all_registered_logins(context=admin_ctx, db=db)
    assert len(directory) == 3

    pending_reqs = list_org_access_requests(context=admin_ctx, db=db)
    assert len(pending_reqs) == 2

    # 4. Admin approves both requests
    approve_org_access_request(pat_req["id"], payload=None, context=admin_ctx, db=db)
    approve_org_access_request(doc_req["id"], payload=None, context=admin_ctx, db=db)

    pat_orgs = list_my_organizations(user=pat_user, db=db)
    assert pat_orgs[0]["roles"] == ["patient"]

    doc_orgs = list_my_organizations(user=doc_user, db=db)
    assert doc_orgs[0]["roles"] == ["clinician"]

    # Non-admin clinician does not inherit organization admin permissions
    doc_ctx = load_authorization_context(db, doc_uid, org_id)
    assert "membership.role.assign" not in doc_ctx.permissions
    assert "patient.read" in doc_ctx.permissions
    assert "assessment.run" in doc_ctx.permissions

    # 5. Requesters received approval notifications & mark_read works
    pat_notifs = list_my_notifications(user=pat_user, db=db)
    assert len(pat_notifs) == 1
    assert pat_notifs[0]["title"] == "Patient portal linked"
    mark_notification_read(pat_notifs[0]["id"], user=pat_user, db=db)
    assert list_my_notifications(user=pat_user, db=db)[0]["read"] is True

    mark_all_notifications_read(user=admin_user, db=db)
    assert all(n["read"] for n in list_my_notifications(user=admin_user, db=db))
