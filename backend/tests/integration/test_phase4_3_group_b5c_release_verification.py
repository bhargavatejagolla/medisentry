from __future__ import annotations

import importlib.util
from pathlib import Path
from uuid import UUID, uuid4

from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.dependencies import get_current_user
from app.auth.schemas import AuthenticatedUser
from app.db.models import (
    Base,
    OrganizationMembershipRow,
    OrganizationRow,
    PatientAccessRow,
    PatientRow,
    PatientUserLinkRow,
    PermissionRow,
    ProfileRow,
    RolePermissionRow,
    RoleRow,
)
from app.db.session import get_db
from app.main import app


def _load_migration_0037():
    path = (
        Path(__file__).resolve().parents[2]
        / "migrations"
        / "versions"
        / "0037_phase4_3_b5_rbac_reconciliation.py"
    )
    spec = importlib.util.spec_from_file_location("m0037", path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _setup_mem_db() -> sessionmaker[Session]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)


def test_phase4_3_group_b5c_all_nine_roles_and_idempotency() -> None:
    session_factory = _setup_mem_db()
    db = session_factory()

    roles = (
        "organization_administrator",
        "platform_administrator",
        "clinician",
        "pharmacist",
        "reviewer",
        "intake_staff",
        "governance_reviewer",
        "auditor",
        "patient",
    )
    role_ids = {r: str(uuid4()) for r in roles}
    for r, rid in role_ids.items():
        db.add(RoleRow(id=rid, name=r, description=r))

    perms = (
        "patient.read", "patient.create", "patient.update",
        "patient.own.read", "patient.own.document.upload", "patient.own.correction.request",
        "assessment.preview", "assessment.run", "assessment.read",
        "alert.read", "alert.review", "dashboard.read",
        "document.read", "document.upload",
        "prescription.review", "prescription.verify", "prescription.reconcile",
        "medication.identity.resolve",
        "membership.read", "membership.role.assign", "membership.manage",
        "audit.read", "organization.manage", "platform.manage",
    )
    perm_ids = {p: str(uuid4()) for p in perms}
    for p, pid in perm_ids.items():
        db.add(PermissionRow(id=pid, code=p, description=p))
    db.flush()

    pre_grants: dict[str, tuple[str, ...]] = {
        "organization_administrator": tuple(p for p in perms if not p.startswith("patient.own.") and p != "platform.manage"),
        "platform_administrator": tuple(p for p in perms if not p.startswith("patient.own.") and p not in ("document.read", "document.upload")),
        "clinician": (
            "patient.read", "patient.create", "patient.update",
            "assessment.preview", "assessment.run", "assessment.read",
            "alert.read", "alert.review", "dashboard.read", "document.read", "document.upload",
            "prescription.review", "prescription.verify", "prescription.reconcile",
            "medication.identity.resolve",
        ),
        "pharmacist": (
            "patient.read", "patient.update",
            "assessment.preview", "assessment.read",
            "alert.read", "alert.review", "dashboard.read", "audit.read",
            "prescription.review", "prescription.verify", "prescription.reconcile",
            "medication.identity.resolve",
        ),
        "reviewer": (
            "patient.read", "assessment.read", "alert.read", "alert.review",
            "dashboard.read", "audit.read", "document.read",
            "prescription.review", "prescription.reconcile",
        ),
        "intake_staff": ("patient.read", "patient.create", "dashboard.read"),
        "governance_reviewer": ("patient.read", "assessment.read", "alert.read", "dashboard.read", "audit.read", "organization.manage"),
        "auditor": ("patient.read", "assessment.read", "alert.read", "dashboard.read", "audit.read"),
        "patient": ("patient.own.read", "patient.own.document.upload", "patient.own.correction.request"),
    }
    for rname, pnames in pre_grants.items():
        for pname in pnames:
            db.add(RolePermissionRow(role_id=role_ids[rname], permission_id=perm_ids[pname]))
    db.commit()
    db.close()

    # Run 0037 upgrade twice to verify idempotency
    m0037 = _load_migration_0037()
    engine = session_factory.kw["bind"]
    for _ in range(2):
        with engine.begin() as conn:
            ctx = MigrationContext.configure(conn)
            with Operations.context(ctx):
                m0037.upgrade()

    db = session_factory()
    org_a = str(uuid4())
    org_b = str(uuid4())
    db.add(OrganizationRow(id=org_a, name="Org A", slug="org-a-b5c", status="active"))
    db.add(OrganizationRow(id=org_b, name="Org B", slug="org-b-b5c", status="active"))

    user_ids = {r: str(uuid4()) for r in roles}
    for rname, uid in user_ids.items():
        db.add(ProfileRow(id=uid, email=f"{rname}@b5c.org", display_name=rname, status="active"))
        if rname != "patient":
            db.add(
                OrganizationMembershipRow(
                    id=str(uuid4()),
                    organization_id=org_a,
                    user_id=uid,
                    role_id=role_ids[rname],
                    status="active",
                )
            )

    pat_id = str(uuid4())
    db.add(PatientRow(id=pat_id, organization_id=org_a, display_name="B5C Patient", age=60, egfr=55.0))
    db.flush()
    db.add(
        PatientAccessRow(
            id=str(uuid4()),
            organization_id=org_a,
            patient_id=pat_id,
            user_id=user_ids["clinician"],
            access_level="write",
            granted_by=user_ids["clinician"],
        )
    )
    db.add(
        PatientUserLinkRow(
            id=str(uuid4()),
            organization_id=org_a,
            patient_id=pat_id,
            user_id=user_ids["patient"],
            verification_status="verified",
        )
    )
    db.commit()
    db.close()

    current_user_box = {"user": AuthenticatedUser(id=UUID(user_ids["organization_administrator"]), email="organization_administrator@b5c.org", role="authenticated")}

    def override_db():
        s = session_factory()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: current_user_box["user"]

    expected_counts = {
        "patient": 3,
        "intake_staff": 5,
        "auditor": 5,
        "governance_reviewer": 6,
        "reviewer": 9,
        "pharmacist": 12,
        "clinician": 15,
        "organization_administrator": 6,
        "platform_administrator": 22,
    }

    try:
        client = TestClient(app)
        headers_a = {"X-Organization-ID": org_a}

        # Verify all 8 non-platform roles via B3B as organization_administrator
        for rname, count in expected_counts.items():
            if rname == "platform_administrator":
                assert client.get(f"/roles/catalogue/{rname}/permissions", headers=headers_a).status_code == 403
                continue
            res = client.get(f"/roles/catalogue/{rname}/permissions", headers=headers_a)
            assert res.status_code == 200, (rname, res.text)
            assert res.json()["summary"]["effective_granted_permissions"] == count, rname

        # Verify platform_administrator via B3B as platform_administrator
        current_user_box["user"] = AuthenticatedUser(id=UUID(user_ids["platform_administrator"]), email="platform_administrator@b5c.org", role="authenticated")
        plat_res = client.get("/roles/catalogue/platform_administrator/permissions", headers=headers_a)
        assert plat_res.status_code == 200
        assert plat_res.json()["summary"]["effective_granted_permissions"] == 22

        # Verify auditor read-only boundary & cross-org isolation
        current_user_box["user"] = AuthenticatedUser(id=UUID(user_ids["auditor"]), email="auditor@b5c.org", role="authenticated")
        assert client.get("/audit/events", headers=headers_a).status_code == 200
        assert client.get("/audit/events", headers={"X-Organization-ID": org_b}).status_code == 403
        assert client.get("/roles/members", headers=headers_a).status_code == 403

        # Verify reviewer boundary
        current_user_box["user"] = AuthenticatedUser(id=UUID(user_ids["reviewer"]), email="reviewer@b5c.org", role="authenticated")
        assert client.get("/workqueue", headers=headers_a).status_code == 200
        assert client.post("/patients", headers=headers_a, json={"display_name": "X"}).status_code == 403

        # Verify clinician clinical boundary
        current_user_box["user"] = AuthenticatedUser(id=UUID(user_ids["clinician"]), email="clinician@b5c.org", role="authenticated")
        assert client.get(f"/patients/{pat_id}", headers=headers_a).status_code == 200
        assert client.get("/roles/members", headers=headers_a).status_code == 403

        # Verify patient portal self-service boundary (cannot access org staff endpoints)
        current_user_box["user"] = AuthenticatedUser(id=UUID(user_ids["patient"]), email="patient@b5c.org", role="authenticated")
        me_res = client.get("/auth/me")
        assert me_res.status_code == 200
        assert client.get("/patients", headers=headers_a).status_code == 403
        assert client.get("/roles/catalogue/patient/permissions", headers=headers_a).status_code == 403
    finally:
        app.dependency_overrides.clear()
