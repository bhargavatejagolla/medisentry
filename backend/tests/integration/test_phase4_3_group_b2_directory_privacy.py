from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.dependencies import get_current_user
from app.auth.schemas import AuthenticatedUser
from app.core.config import get_settings
from app.db.models import (
    Base,
    OrganizationAccessRequestRow,
    OrganizationMembershipRow,
    OrganizationRow,
    PatientRow,
    PatientUserLinkRow,
    PermissionRow,
    ProfileRow,
    RolePermissionRow,
    RoleRow,
)
from app.db.session import SessionLocal, get_db
from app.main import app


def _setup_mem_db() -> sessionmaker[Session]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)


def test_phase4_3_group_b2_directory_org_isolation_and_onboarding() -> None:
    session_factory = _setup_mem_db()
    db = session_factory()

    org_a = str(uuid4())
    org_b = str(uuid4())
    db.add(OrganizationRow(id=org_a, name="Hospital Alpha", slug="hosp-alpha", status="active"))
    db.add(OrganizationRow(id=org_b, name="Hospital Beta", slug="hosp-beta", status="active"))

    admin_role_id, clin_role_id, pharm_role_id = str(uuid4()), str(uuid4()), str(uuid4())
    db.add(RoleRow(id=admin_role_id, name="organization_administrator", description="Admin"))
    db.add(RoleRow(id=clin_role_id, name="clinician", description="Clinician"))
    db.add(RoleRow(id=pharm_role_id, name="pharmacist", description="Pharmacist"))

    perms = {c: str(uuid4()) for c in ("membership.read", "membership.role.assign", "patient.read")}
    for code, pid in perms.items():
        db.add(PermissionRow(id=pid, code=code, description=code))
    db.flush()
    for pid in perms.values():
        db.add(RolePermissionRow(role_id=admin_role_id, permission_id=pid))
    db.add(RolePermissionRow(role_id=clin_role_id, permission_id=perms["patient.read"]))

    admin_a = str(uuid4())
    clin_a = str(uuid4())
    revoked_a = str(uuid4())
    pending_a = str(uuid4())
    patient_a_verified = str(uuid4())
    patient_a_pending = str(uuid4())
    org_b_user = str(uuid4())
    unaffiliated_user = str(uuid4())

    for uid, email, name in (
        (admin_a, "admin.a@alpha.org", "Admin Alpha"),
        (clin_a, "clin.a@alpha.org", "Clinician Alpha"),
        (revoked_a, "revoked.a@alpha.org", "Revoked Alpha"),
        (pending_a, "pending.a@alpha.org", "Pending Applicant Alpha"),
        (patient_a_verified, "pat.v@alpha.org", "Verified Patient Alpha"),
        (patient_a_pending, "pat.p@alpha.org", "Unverified Patient Alpha"),
        (org_b_user, "secret.b@beta.org", "Secret Beta User"),
        (unaffiliated_user, "new.hire@external.org", "New Hire External"),
    ):
        db.add(ProfileRow(id=uid, email=email, display_name=name, status="active"))

    # Memberships
    db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_a, user_id=admin_a, role_id=admin_role_id, status="active"))
    db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_a, user_id=clin_a, role_id=clin_role_id, status="active"))
    db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_a, user_id=revoked_a, role_id=clin_role_id, status="revoked"))
    db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_b, user_id=org_b_user, role_id=admin_role_id, status="active"))

    # Access requests: pending in Org A vs pending in Org B
    db.add(OrganizationAccessRequestRow(id=str(uuid4()), organization_id=org_a, requester_user_id=pending_a, request_type="staff_pharmacist", status="pending"))
    db.add(OrganizationAccessRequestRow(id=str(uuid4()), organization_id=org_b, requester_user_id=org_b_user, request_type="staff_clinician", status="pending"))

    # Patient links: verified in Org A vs pending in Org A vs verified in Org B
    pat_a1, pat_a2, pat_b1 = str(uuid4()), str(uuid4()), str(uuid4())
    db.add(PatientRow(id=pat_a1, organization_id=org_a, display_name="Alpha Pat 1"))
    db.add(PatientRow(id=pat_a2, organization_id=org_a, display_name="Alpha Pat 2"))
    db.add(PatientRow(id=pat_b1, organization_id=org_b, display_name="Beta Pat 1"))
    db.flush()

    db.add(PatientUserLinkRow(id=str(uuid4()), organization_id=org_a, patient_id=pat_a1, user_id=patient_a_verified, verification_status="verified", verified_at=datetime.now(UTC)))
    db.add(PatientUserLinkRow(id=str(uuid4()), organization_id=org_a, patient_id=pat_a2, user_id=patient_a_pending, verification_status="pending"))
    db.add(PatientUserLinkRow(id=str(uuid4()), organization_id=org_b, patient_id=pat_b1, user_id=org_b_user, verification_status="verified", verified_at=datetime.now(UTC)))

    db.commit()
    db.close()

    current_user_box = {"user": AuthenticatedUser(id=UUID(admin_a), email="admin.a@alpha.org", role="authenticated")}

    def override_db():
        s = session_factory()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: current_user_box["user"]

    try:
        client = TestClient(app)
        headers_a = {"X-Organization-ID": org_a}

        # 1. Org A directory contains ONLY Org A active/pending/verified-linked users
        dir_res = client.get("/roles/directory", headers=headers_a)
        assert dir_res.status_code == 200, dir_res.text
        returned_ids = {item["user_id"] for item in dir_res.json()}
        assert returned_ids == {admin_a, clin_a, pending_a, patient_a_verified}
        assert org_b_user not in returned_ids
        assert revoked_a not in returned_ids
        assert patient_a_pending not in returned_ids
        assert unaffiliated_user not in returned_ids

        # 2. Search query works within Org A only (does not match Org B)
        search_res = client.get("/roles/directory?q=Beta", headers=headers_a)
        assert search_res.status_code == 200
        assert search_res.json() == []

        # 3. Email onboarding still works for an unaffiliated user not in Org A's directory
        onboard_res = client.post(
            "/roles/members",
            headers=headers_a,
            json={"email": "new.hire@external.org", "role_key": "pharmacist"},
        )
        assert onboard_res.status_code == 201, onboard_res.text
        assert onboard_res.json()["role_key"] == "pharmacist"

        # Now the newly onboarded user appears in Org A's directory
        dir_after = client.get("/roles/directory", headers=headers_a)
        assert unaffiliated_user in {item["user_id"] for item in dir_after.json()}

        # 4. Role replacement & revocation remain functional
        replace_res = client.post(
            f"/roles/members/{unaffiliated_user}",
            headers=headers_a,
            json={"role_key": "clinician"},
        )
        assert replace_res.status_code == 204
        revoke_res = client.delete(
            f"/roles/members/{unaffiliated_user}/clinician",
            headers=headers_a,
        )
        assert revoke_res.status_code == 204

        # 5. Missing permission (clinician) -> 403
        current_user_box["user"] = AuthenticatedUser(id=UUID(clin_a), email="clin.a@alpha.org", role="authenticated")
        assert client.get("/roles/directory", headers=headers_a).status_code == 403

        # 6. Cross-organization header rejected -> 403; missing header -> 400
        current_user_box["user"] = AuthenticatedUser(id=UUID(admin_a), email="admin.a@alpha.org", role="authenticated")
        assert client.get("/roles/directory", headers={"X-Organization-ID": org_b}).status_code == 403
        assert client.get("/roles/directory").status_code == 400
    finally:
        app.dependency_overrides.clear()


@pytest.mark.skipif(
    not get_settings().database_url.startswith("postgresql"),
    reason="PostgreSQL DATABASE_URL required for live RLS directory isolation test.",
)
def test_phase4_3_group_b2_live_postgresql_rls_directory_isolation() -> None:
    """Verify under a NOBYPASSRLS PostgreSQL role that Org A cannot read Org B directory records even without SQL WHERE."""
    db = SessionLocal()
    org_a, org_b = str(uuid4()), str(uuid4())
    uid_a, uid_b = str(uuid4()), str(uuid4())
    probe_role = f"rls_dir_probe_{uuid4().hex[:8]}"

    try:
        role_row = db.scalar(select(RoleRow).where(RoleRow.name == "organization_administrator"))
        assert role_row is not None

        db.add(OrganizationRow(id=org_a, name="PG RLS Org A", slug=f"pg-a-{org_a[:8]}", status="active"))
        db.add(OrganizationRow(id=org_b, name="PG RLS Org B", slug=f"pg-b-{org_b[:8]}", status="active"))
        db.add(ProfileRow(id=uid_a, email=f"a-{uid_a[:8]}@pg.test", display_name="PG Admin A", status="active"))
        db.add(ProfileRow(id=uid_b, email=f"b-{uid_b[:8]}@pg.test", display_name="PG Admin B", status="active"))
        db.flush()

        db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_a, user_id=uid_a, role_id=role_row.id, status="active"))
        db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_b, user_id=uid_b, role_id=role_row.id, status="active"))
        db.add(OrganizationAccessRequestRow(id=str(uuid4()), organization_id=org_b, requester_user_id=uid_b, request_type="staff_clinician", status="pending"))
        db.commit()

        with db.connection() as conn:
            conn.execute(text(f"CREATE ROLE {probe_role} NOLOGIN NOBYPASSRLS"))
            conn.execute(text(f"GRANT {probe_role} TO CURRENT_USER"))
            conn.execute(text(f"GRANT USAGE ON SCHEMA public TO {probe_role}"))
            conn.execute(text(f"GRANT SELECT ON public.profiles, public.organization_memberships, public.organization_access_requests, public.patient_user_links TO {probe_role}"))
            conn.execute(text(f"SET LOCAL ROLE {probe_role}"))
            r_info = conn.execute(
                text("SELECT current_user, r.rolsuper, r.rolbypassrls FROM pg_roles r WHERE r.rolname = current_user")
            ).one()
            assert r_info[0] == probe_role and r_info[1] is False and r_info[2] is False
            conn.execute(
                text(
                    "SELECT set_config('app.user_id', :u, true), "
                    "set_config('app.organization_id', :o, true), "
                    "set_config('app.permission', 'membership.role.assign', true)"
                ),
                {"u": uid_a, "o": org_a},
            )

            # Even without WHERE organization_id = org_a, RLS hides Org B memberships & requests
            visible_members = {
                str(r[0])
                for r in conn.execute(
                    text("SELECT user_id FROM public.organization_memberships WHERE user_id IN (:ua, :ub)"),
                    {"ua": uid_a, "ub": uid_b},
                ).fetchall()
            }
            assert visible_members == {uid_a}

            visible_reqs = conn.execute(
                text("SELECT requester_user_id FROM public.organization_access_requests WHERE requester_user_id = :ub"),
                {"ub": uid_b},
            ).fetchall()
            assert visible_reqs == []

            # profiles_self_select prevents reading Org B's ProfileRow
            visible_profiles = {
                str(r[0])
                for r in conn.execute(
                    text("SELECT id FROM public.profiles WHERE id IN (:ua, :ub)"),
                    {"ua": uid_a, "ub": uid_b},
                ).fetchall()
            }
            assert visible_profiles == {uid_a}
            conn.rollback()
    finally:
        db.rollback()
        try:
            db.execute(text("DELETE FROM organization_access_requests WHERE organization_id IN (:a, :b)"), {"a": org_a, "b": org_b})
            db.execute(text("DELETE FROM organization_memberships WHERE organization_id IN (:a, :b)"), {"a": org_a, "b": org_b})
            db.execute(text("DELETE FROM profiles WHERE id IN (:a, :b)"), {"a": uid_a, "b": uid_b})
            db.execute(text("DELETE FROM organizations WHERE id IN (:a, :b)"), {"a": org_a, "b": org_b})
            db.commit()
        finally:
            db.close()
