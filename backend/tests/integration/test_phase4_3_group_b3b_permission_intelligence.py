from __future__ import annotations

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
    OrganizationMembershipRow,
    OrganizationRow,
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


def test_phase4_3_group_b3b_permission_intelligence_api_and_db_truth() -> None:
    session_factory = _setup_mem_db()
    db = session_factory()

    org_a = str(uuid4())
    org_b = str(uuid4())
    db.add(OrganizationRow(id=org_a, name="Org A", slug="org-a-b3b", status="active"))
    db.add(OrganizationRow(id=org_b, name="Org B", slug="org-b-b3b", status="active"))

    all_nine_roles = (
        "patient",
        "clinician",
        "pharmacist",
        "reviewer",
        "intake_staff",
        "governance_reviewer",
        "auditor",
        "organization_administrator",
        "platform_administrator",
    )
    role_ids = {r: str(uuid4()) for r in all_nine_roles}
    for r_name, rid in role_ids.items():
        db.add(RoleRow(id=rid, name=r_name, description=f"{r_name} desc"))

    perm_codes = (
        "membership.read",
        "platform.manage",
        "patient.read",
        "assessment.run",
        "prescription.verify",
        "audit.read",
        "custom.unclassified.perm",
    )
    perm_ids = {p: str(uuid4()) for p in perm_codes}
    for p_code, pid in perm_ids.items():
        db.add(PermissionRow(id=pid, code=p_code, description=f"DB desc for {p_code}"))
    db.flush()

    # Grant org_admin membership.read + audit.read; platform_admin gets platform.manage + membership.read
    db.add(RolePermissionRow(role_id=role_ids["organization_administrator"], permission_id=perm_ids["membership.read"]))
    db.add(RolePermissionRow(role_id=role_ids["organization_administrator"], permission_id=perm_ids["audit.read"]))
    db.add(RolePermissionRow(role_id=role_ids["platform_administrator"], permission_id=perm_ids["membership.read"]))
    db.add(RolePermissionRow(role_id=role_ids["platform_administrator"], permission_id=perm_ids["platform.manage"]))
    # Grant clinician assessment.run + custom unclassified permission (deliberately different from catalogue.py!)
    db.add(RolePermissionRow(role_id=role_ids["clinician"], permission_id=perm_ids["assessment.run"]))
    db.add(RolePermissionRow(role_id=role_ids["clinician"], permission_id=perm_ids["custom.unclassified.perm"]))
    # Grant auditor audit.read only
    db.add(RolePermissionRow(role_id=role_ids["auditor"], permission_id=perm_ids["audit.read"]))

    org_admin_uid, plat_uid, auditor_uid = str(uuid4()), str(uuid4()), str(uuid4())
    for uid, email in (
        (org_admin_uid, "orgadmin@a.org"),
        (plat_uid, "plat@a.org"),
        (auditor_uid, "audit@a.org"),
    ):
        db.add(ProfileRow(id=uid, email=email, display_name=email, status="active"))

    db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_a, user_id=org_admin_uid, role_id=role_ids["organization_administrator"], status="active"))
    db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_a, user_id=plat_uid, role_id=role_ids["platform_administrator"], status="active"))
    db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_a, user_id=auditor_uid, role_id=role_ids["auditor"], status="active"))
    db.commit()
    db.close()

    current_user_box = {"user": AuthenticatedUser(id=UUID(org_admin_uid), email="orgadmin@a.org", role="authenticated")}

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

        # 1. Unauthenticated request without override fails (401/403)
        app.dependency_overrides.pop(get_current_user, None)
        unauth_res = client.get("/roles/catalogue/clinician/permissions", headers=headers_a)
        assert unauth_res.status_code in (401, 403)
        app.dependency_overrides[get_current_user] = lambda: current_user_box["user"]

        # 2. Default catalogue returns 6 assignable roles with metadata
        cat_res = client.get("/roles/catalogue", headers=headers_a)
        assert cat_res.status_code == 200
        assert {r["key"] for r in cat_res.json()} == {
            "clinician", "pharmacist", "reviewer", "intake_staff", "governance_reviewer", "auditor"
        }

        # 3. include_reserved=true for org_admin includes organization_administrator & patient, but NOT platform_administrator
        cat_res_all = client.get("/roles/catalogue?include_reserved=true", headers=headers_a)
        assert cat_res_all.status_code == 200
        keys_for_org_admin = {r["key"] for r in cat_res_all.json()}
        assert "organization_administrator" in keys_for_org_admin
        assert "patient" in keys_for_org_admin
        assert "platform_administrator" not in keys_for_org_admin

        # 4. Inspecting all 8 non-platform roles succeeds for org_admin; platform_administrator -> 403
        for rk in (
            "patient",
            "clinician",
            "pharmacist",
            "reviewer",
            "intake_staff",
            "governance_reviewer",
            "auditor",
            "organization_administrator",
        ):
            r_res = client.get(f"/roles/catalogue/{rk}/permissions", headers=headers_a)
            assert r_res.status_code == 200, (rk, r_res.text)
            assert r_res.json()["source_of_truth"] == "postgresql"
            assert r_res.json()["scope"] == "global_role_template"

        assert client.get("/roles/catalogue/platform_administrator/permissions", headers=headers_a).status_code == 403

        # 5. Clinician reflects actual DB RolePermissionRow (including unclassified perm, NOT catalogue.py)
        clin_data = client.get("/roles/catalogue/clinician/permissions", headers=headers_a).json()
        assert clin_data["summary"]["total_registered_permissions"] == 7
        assert clin_data["summary"]["effective_granted_permissions"] == 2
        assert clin_data["summary"]["ungranted_permissions"] == 5
        assert clin_data["summary"]["unclassified_permission_count"] == 1
        by_key = {p["key"]: p for p in clin_data["permissions"]}
        assert by_key["assessment.run"]["granted"] is True
        assert by_key["patient.read"]["granted"] is False
        assert by_key["custom.unclassified.perm"]["granted"] is True
        assert by_key["custom.unclassified.perm"]["classified"] is False
        assert by_key["custom.unclassified.perm"]["category"] == "Unclassified"

        # 6. Dynamic DB change immediately reflects in API (add & remove RolePermissionRow)
        mut_db = session_factory()
        mut_db.add(RolePermissionRow(role_id=role_ids["clinician"], permission_id=perm_ids["patient.read"]))
        mut_db.commit()
        clin_after_add = client.get("/roles/catalogue/clinician/permissions", headers=headers_a).json()
        assert clin_after_add["summary"]["effective_granted_permissions"] == 3
        mut_db.query(RolePermissionRow).filter_by(
            role_id=role_ids["clinician"], permission_id=perm_ids["patient.read"]
        ).delete()
        mut_db.commit()
        mut_db.close()
        clin_after_del = client.get("/roles/catalogue/clinician/permissions", headers=headers_a).json()
        assert clin_after_del["summary"]["effective_granted_permissions"] == 2

        # 7. Unknown role -> 404; cross-org -> 403; missing membership.read (auditor) -> 403
        assert client.get("/roles/catalogue/nonexistent_role/permissions", headers=headers_a).status_code == 404
        assert client.get("/roles/catalogue/clinician/permissions", headers={"X-Organization-ID": org_b}).status_code == 403
        current_user_box["user"] = AuthenticatedUser(id=UUID(auditor_uid), email="audit@a.org", role="authenticated")
        assert client.get("/roles/catalogue/clinician/permissions", headers=headers_a).status_code == 403

        # 8. Platform operator (platform.manage) CAN inspect platform_administrator
        current_user_box["user"] = AuthenticatedUser(id=UUID(plat_uid), email="plat@a.org", role="authenticated")
        plat_cat = client.get("/roles/catalogue?include_reserved=true", headers=headers_a)
        assert "platform_administrator" in {r["key"] for r in plat_cat.json()}
        plat_res = client.get("/roles/catalogue/platform_administrator/permissions", headers=headers_a)
        assert plat_res.status_code == 200
        assert plat_res.json()["role"]["audience"] == "platform"
    finally:
        app.dependency_overrides.clear()


def test_phase4_3_group_b3b_empty_permission_registry() -> None:
    session_factory = _setup_mem_db()
    db = session_factory()
    org_id = str(uuid4())
    db.add(OrganizationRow(id=org_id, name="Empty Perm Org", slug="empty-perm-org", status="active"))
    role_id = str(uuid4())
    db.add(RoleRow(id=role_id, name="clinician", description="Clinician"))
    uid = str(uuid4())
    db.add(ProfileRow(id=uid, email="u@empty.org", display_name="U", status="active"))
    db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_id, user_id=uid, role_id=role_id, status="active"))
    db.commit()
    db.close()

    from app.authorization.permissions import AuthorizationContext
    from app.authorization.role_service import get_role_permissions_detail

    ctx = AuthorizationContext(
        user_id=UUID(uid),
        organization_id=UUID(org_id),
        membership_id=uuid4(),
        permissions=frozenset({"membership.read"}),
        role_keys=frozenset({"organization_administrator"}),
    )
    s = session_factory()
    try:
        res = get_role_permissions_detail(s, ctx, "clinician")
        assert res["permissions"] == []
        assert res["summary"]["total_registered_permissions"] == 0
        assert res["summary"]["effective_granted_permissions"] == 0
    finally:
        s.close()


@pytest.mark.skipif(
    not get_settings().database_url.startswith("postgresql"),
    reason="PostgreSQL DATABASE_URL required for live RLS permission intelligence test.",
)
def test_phase4_3_group_b3b_live_postgresql_rls_inspection() -> None:
    """Verify under NOBYPASSRLS on live PostgreSQL that Permission Intelligence reads live DB grants cleanly."""
    db = SessionLocal()
    org_id = str(uuid4())
    uid = str(uuid4())
    probe_role = f"rls_b3b_probe_{uuid4().hex[:8]}"
    try:
        admin_role = db.scalar(select(RoleRow).where(RoleRow.name == "organization_administrator"))
        assert admin_role is not None
        db.add(OrganizationRow(id=org_id, name="PG B3B Org", slug=f"pg-b3b-{org_id[:8]}", status="active"))
        db.add(ProfileRow(id=uid, email=f"b3b-{uid[:8]}@pg.test", display_name="PG B3B Admin", status="active"))
        db.flush()
        db.add(OrganizationMembershipRow(id=str(uuid4()), organization_id=org_id, user_id=uid, role_id=admin_role.id, status="active"))
        db.commit()

        with db.connection() as conn:
            conn.execute(text(f"CREATE ROLE {probe_role} NOLOGIN NOBYPASSRLS"))
            conn.execute(text(f"GRANT {probe_role} TO CURRENT_USER"))
            conn.execute(text(f"GRANT USAGE ON SCHEMA public TO {probe_role}"))
            conn.execute(text(f"GRANT SELECT ON public.roles, public.permissions, public.role_permissions, public.profiles, public.organization_memberships, public.organizations TO {probe_role}"))
            conn.execute(text(f"SET LOCAL ROLE {probe_role}"))
            conn.execute(
                text("SELECT set_config('app.user_id', :u, true), set_config('app.organization_id', :o, true), set_config('app.permission', 'membership.read', true)"),
                {"u": uid, "o": org_id},
            )
            role_cnt = conn.execute(text("SELECT count(*) FROM public.roles")).scalar_one()
            perm_cnt = conn.execute(text("SELECT count(*) FROM public.permissions")).scalar_one()
            assert int(role_cnt) == 9
            assert int(perm_cnt) == 24
            conn.rollback()
    finally:
        db.rollback()
        try:
            db.execute(text("DELETE FROM organization_memberships WHERE organization_id = :o"), {"o": org_id})
            db.execute(text("DELETE FROM profiles WHERE id = :u"), {"u": uid})
            db.execute(text("DELETE FROM organizations WHERE id = :o"), {"o": org_id})
            db.commit()
        finally:
            db.close()
