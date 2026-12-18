from __future__ import annotations

from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.dependencies import get_current_user
from app.auth.schemas import AuthenticatedUser
from app.db.models import (
    AuditEventRow,
    Base,
    OperationalNotificationRow,
    OrganizationAccessRequestRow,
    OrganizationMembershipRow,
    OrganizationRow,
    PatientAccessRow,
    PatientIdentifierRow,
    PermissionRow,
    ProfileRow,
    RolePermissionRow,
    RoleRow,
)
from app.db.session import get_db
from app.main import app


def _setup_mem_db() -> sessionmaker[Session]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)


def test_phase4_2_staff_lifecycle_and_access_request_auditing() -> None:
    session_factory = _setup_mem_db()
    db = session_factory()

    org_id = str(uuid4())
    db.add(OrganizationRow(id=org_id, name="Chandrapuri Demo", slug="chandrapuri-4-2", status="active"))

    admin_role_id, clin_role_id, pharm_role_id = str(uuid4()), str(uuid4()), str(uuid4())
    db.add(RoleRow(id=admin_role_id, name="organization_administrator", description="Admin"))
    db.add(RoleRow(id=clin_role_id, name="clinician", description="Clinician"))
    db.add(RoleRow(id=pharm_role_id, name="pharmacist", description="Pharmacist"))

    perms = {c: str(uuid4()) for c in ("organization.manage", "membership.read", "membership.role.assign", "audit.read")}
    for code, pid in perms.items():
        db.add(PermissionRow(id=pid, code=code, description=code))
    db.flush()
    for pid in perms.values():
        db.add(RolePermissionRow(role_id=admin_role_id, permission_id=pid))

    admin_uid = str(uuid4())
    staff_uid = str(uuid4())
    applicant_uid = str(uuid4())
    for uid, email, name in (
        (admin_uid, "admin@hosp.org", "Admin"),
        (staff_uid, "staff@hosp.org", "Dr. Staff"),
        (applicant_uid, "pharm@hosp.org", "Pharmacist Applicant"),
    ):
        db.add(ProfileRow(id=uid, email=email, display_name=name, status="active"))

    db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_id, user_id=admin_uid, role_id=admin_role_id, status="active"))
    db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_id, user_id=staff_uid, role_id=clin_role_id, status="revoked"))

    req_approve_id = str(uuid4())
    req_reject_id = str(uuid4())
    db.add(
        OrganizationAccessRequestRow(
            id=req_approve_id,
            organization_id=org_id,
            requester_user_id=applicant_uid,
            request_type="staff_pharmacist",
            status="pending",
        )
    )
    db.add(
        OrganizationAccessRequestRow(
            id=req_reject_id,
            organization_id=org_id,
            requester_user_id=staff_uid,
            request_type="staff_clinician",
            status="pending",
        )
    )
    db.commit()
    db.close()

    def override_db():
        s = session_factory()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        id=UUID(admin_uid), email="admin@hosp.org", role="authenticated"
    )

    try:
        client = TestClient(app)
        headers = {"X-Organization-ID": org_id}

        # 1. Revoked members are excluded from default /roles/members list
        members_res = client.get("/roles/members", headers=headers)
        assert members_res.status_code == 200
        assert [m["user_id"] for m in members_res.json()] == [admin_uid]

        # 2. Revoked membership cannot be reactivated via PATCH /status
        reactivate_revoked = client.patch(
            f"/roles/members/{staff_uid}/status",
            headers=headers,
            json={"status": "active"},
        )
        assert reactivate_revoked.status_code == 404

        # 3. Admin cannot suspend self
        self_suspend = client.patch(
            f"/roles/members/{admin_uid}/status",
            headers=headers,
            json={"status": "suspended"},
        )
        assert self_suspend.status_code == 400

        # 4. Approve access request with review_note -> creates membership, notification, and audit event
        approve_res = client.post(
            f"/roles/access-requests/{req_approve_id}/approve",
            headers=headers,
            json={"review_note": "Verified pharmacy license"},
        )
        assert approve_res.status_code == 200, approve_res.text
        assert approve_res.json()["status"] == "approved"

        # 5. Re-approving same request returns 409
        dup_res = client.post(f"/roles/access-requests/{req_approve_id}/approve", headers=headers, json={})
        assert dup_res.status_code == 409

        # 6. Reject second request with review_note -> creates notification + audit event
        reject_res = client.post(
            f"/roles/access-requests/{req_reject_id}/reject",
            headers=headers,
            json={"review_note": "Duplicate request"},
        )
        assert reject_res.status_code == 200
        assert reject_res.json()["status"] == "rejected"

        # Verify persisted audit events & notifications
        check_db = session_factory()
        try:
            actions = {
                row.action
                for row in check_db.scalars(
                    select(AuditEventRow).where(AuditEventRow.organization_id == org_id)
                ).all()
            }
            assert {"access_request_approved", "access_request_rejected", "permission_change"}.issubset(actions)
            notifs = check_db.scalars(
                select(OperationalNotificationRow).where(OperationalNotificationRow.organization_id == org_id)
            ).all()
            assert len(notifs) == 2
        finally:
            check_db.close()
    finally:
        app.dependency_overrides.clear()


def test_phase4_2_patient_link_approval_grants_access_and_identifier() -> None:
    session_factory = _setup_mem_db()
    db = session_factory()

    org_id = str(uuid4())
    db.add(OrganizationRow(id=org_id, name="Chandrapuri Demo", slug="chandrapuri-patient-link", status="active"))

    admin_role_id = str(uuid4())
    db.add(RoleRow(id=admin_role_id, name="organization_administrator", description="Admin"))
    perms = {c: str(uuid4()) for c in ("organization.manage", "membership.role.assign", "patient.read")}
    for code, pid in perms.items():
        db.add(PermissionRow(id=pid, code=code, description=code))
    db.flush()
    for pid in perms.values():
        db.add(RolePermissionRow(role_id=admin_role_id, permission_id=pid))

    admin_uid = str(uuid4())
    patient_uid = str(uuid4())
    db.add(ProfileRow(id=admin_uid, email="admin2@hosp.org", display_name="Admin", status="active"))
    db.add(ProfileRow(id=patient_uid, email="charan@hosp.org", display_name="Charan Teja", status="active"))
    db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_id, user_id=admin_uid, role_id=admin_role_id, status="active"))

    req_id = str(uuid4())
    db.add(
        OrganizationAccessRequestRow(
            id=req_id,
            organization_id=org_id,
            requester_user_id=patient_uid,
            request_type="patient_link",
            patient_display_name="Charan Teja",
            status="pending",
        )
    )
    db.commit()
    db.close()

    def override_db():
        s = session_factory()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        id=UUID(admin_uid), email="admin2@hosp.org", role="authenticated"
    )

    try:
        client = TestClient(app)
        headers = {"X-Organization-ID": org_id}

        approve_res = client.post(f"/roles/access-requests/{req_id}/approve", headers=headers, json={})
        assert approve_res.status_code == 200, approve_res.text

        patients_res = client.get("/patients", headers=headers)
        assert patients_res.status_code == 200, patients_res.text
        rows = patients_res.json()
        assert len(rows) == 1
        assert rows[0]["display_name"] == "Charan Teja"
        assert rows[0]["identifiers"]
        assert rows[0]["identifiers"][0]["value"].startswith("MS-")
    finally:
        app.dependency_overrides.clear()
