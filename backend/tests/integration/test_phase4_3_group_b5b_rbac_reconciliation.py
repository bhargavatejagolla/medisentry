from __future__ import annotations

import importlib.util
from pathlib import Path
from uuid import UUID, uuid4

from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.dependencies import get_current_user
from app.auth.schemas import AuthenticatedUser
from app.db.models import (
    AlertRow,
    AssessmentRow,
    Base,
    ClinicalEvidenceRegistryRow,
    ClinicalSourceRow,
    MedicationCatalogueVersionRow,
    OrganizationMembershipRow,
    OrganizationRow,
    PatientAccessRow,
    PatientDocumentRow,
    PatientRow,
    PermissionRow,
    PrescriptionProcessingJobRow,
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


def _seed_pre_0037_rbac(db: Session) -> dict[str, str]:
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
    return role_ids


def _get_role_grant_map(db: Session) -> dict[str, set[str]]:
    rows = db.execute(
        select(RoleRow.name, PermissionRow.code)
        .join(RolePermissionRow, RolePermissionRow.role_id == RoleRow.id)
        .join(PermissionRow, PermissionRow.id == RolePermissionRow.permission_id)
    ).all()
    out: dict[str, set[str]] = {}
    for rname, pcode in rows:
        out.setdefault(str(rname), set()).add(str(pcode))
    return out


def test_phase4_3_group_b5b_migration_upgrade_downgrade_and_d1_d5_enforcement() -> None:
    session_factory = _setup_mem_db()
    db = session_factory()
    role_ids = _seed_pre_0037_rbac(db)
    pre_map = _get_role_grant_map(db)
    assert len(pre_map["organization_administrator"]) == 20
    assert "organization.manage" in pre_map["governance_reviewer"]
    assert "patient.update" in pre_map["pharmacist"]
    assert "document.read" not in pre_map["pharmacist"]
    assert "document.upload" not in pre_map["intake_staff"]
    db.close()

    # 1. Run 0037 upgrade -> downgrade -> upgrade on isolated DB
    m0037 = _load_migration_0037()
    engine = session_factory.kw["bind"]
    with engine.begin() as conn:
        ctx = MigrationContext.configure(conn)
        with Operations.context(ctx):
            m0037.upgrade()

    db = session_factory()
    post_map = _get_role_grant_map(db)
    assert post_map["organization_administrator"] == {
        "organization.manage",
        "membership.read",
        "membership.role.assign",
        "membership.manage",
        "audit.read",
        "dashboard.read",
    }
    assert "organization.manage" not in post_map["governance_reviewer"]
    assert "governance.manage" in post_map["governance_reviewer"]
    assert "document.read" in post_map["pharmacist"]
    assert "patient.update" not in post_map["pharmacist"]
    assert {"document.read", "document.upload"}.issubset(post_map["intake_staff"])
    assert {"governance.manage", "document.read", "document.upload"}.issubset(post_map["platform_administrator"])
    assert post_map["clinician"] == pre_map["clinician"]
    assert post_map["auditor"] == pre_map["auditor"]
    assert post_map["patient"] == pre_map["patient"]
    db.close()

    # Downgrade restores exact pre-0037 state
    with engine.begin() as conn:
        ctx = MigrationContext.configure(conn)
        with Operations.context(ctx):
            m0037.downgrade()
    db = session_factory()
    assert _get_role_grant_map(db) == pre_map
    db.close()

    # Upgrade again (idempotent)
    with engine.begin() as conn:
        ctx = MigrationContext.configure(conn)
        with Operations.context(ctx):
            m0037.upgrade()

    # 2. Seed org, users, patient, documents, Rx job, alert, evidence, catalogue version
    db = session_factory()
    org_id = str(uuid4())
    db.add(OrganizationRow(id=org_id, name="B5B Hospital", slug="b5b-hosp", status="active"))

    admin_uid, gov_uid, pharm_uid, intake_uid, clin_uid = (str(uuid4()) for _ in range(5))
    for uid, email, rname in (
        (admin_uid, "admin@b5b.org", "organization_administrator"),
        (gov_uid, "gov@b5b.org", "governance_reviewer"),
        (pharm_uid, "pharm@b5b.org", "pharmacist"),
        (intake_uid, "intake@b5b.org", "intake_staff"),
        (clin_uid, "clin@b5b.org", "clinician"),
    ):
        db.add(ProfileRow(id=uid, email=email, display_name=email, status="active"))
        db.add(
            OrganizationMembershipRow(
                id=str(uuid4()),
                organization_id=org_id,
                user_id=uid,
                role_id=role_ids[rname],
                status="active",
            )
        )

    pat_id = str(uuid4())
    db.add(PatientRow(id=pat_id, organization_id=org_id, display_name="Test Patient", age=55, egfr=60.0))
    db.flush()
    for uid in (pharm_uid, intake_uid, clin_uid):
        db.add(
            PatientAccessRow(
                id=str(uuid4()),
                organization_id=org_id,
                patient_id=pat_id,
                user_id=uid,
                access_level="write",
                granted_by=clin_uid,
            )
        )

    ass_id = str(uuid4())
    db.add(
        AssessmentRow(
            id=ass_id,
            patient_id=pat_id,
            triggered_by=clin_uid,
            reference_version="v1",
            completeness_status="complete",
            summary_json="{}",
            disclaimer="Support only",
            no_issue_statement="None",
        )
    )
    db.add(
        AlertRow(
            id=str(uuid4()),
            assessment_id=ass_id,
            issue_type="renal",
            severity="high",
            rule_id="REN001",
            reference_version="v1",
            med_ids_json="[]",
            med_names_json='["Metformin"]',
            match_confidences_json="[]",
            suggested_action="Monitor",
            review_status="open",
        )
    )

    doc_id = str(uuid4())
    db.add(
        PatientDocumentRow(
            id=doc_id,
            organization_id=org_id,
            patient_id=pat_id,
            uploaded_by=intake_uid,
            bucket_id="prescriptions",
            object_path=f"{org_id}/{pat_id}/rx.png",
            original_filename="rx.png",
            content_type="image/png",
            size_bytes=100,
            sha256_hex="abc",
        )
    )
    job_id = str(uuid4())
    db.add(
        PrescriptionProcessingJobRow(
            id=job_id,
            organization_id=org_id,
            patient_id=pat_id,
            document_id=doc_id,
            requested_by=intake_uid,
            status="needs_review",
        )
    )

    src_id = str(uuid4())
    db.add(
        ClinicalSourceRow(
            id=src_id,
            source_code="SRC-B5B",
            organization="NLM",
            source_name="DailyMed",
            source_type="regulatory_label",
            publication_version="2026",
            permitted_use="CDS reference",
            review_status="approved",
        )
    )
    db.flush()
    ev_id = str(uuid4())
    db.add(
        ClinicalEvidenceRegistryRow(
            id=ev_id,
            evidence_code="EV-B5B-01",
            source_id=src_id,
            locator="Section 7",
            summary_text="Test",
            evidence_quality="high",
            applicable_concepts_json='["warfarin"]',
            limitations="None",
            review_status="draft",
        )
    )
    ver_id = str(uuid4())
    db.add(
        MedicationCatalogueVersionRow(
            id=ver_id,
            version_tag="v-b5b",
            source_name="local",
            status="validated",
            is_active=False,
        )
    )
    db.commit()
    db.close()

    current_user_box = {"user": AuthenticatedUser(id=UUID(admin_uid), email="admin@b5b.org", role="authenticated")}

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
        headers = {"X-Organization-ID": org_id}

        # D1 & D2: Org admin gets non-PHI overview counts WITHOUT alert.read/patient.read,
        # and is blocked (403) from clinical/patient/alert/governance endpoints
        ov_res = client.get("/organization/overview", headers=headers)
        assert ov_res.status_code == 200, ov_res.text
        assert ov_res.json()["operations"]["open_safety_findings"] == 1
        assert client.get("/patients", headers=headers).status_code == 403
        assert client.get("/workqueue", headers=headers).status_code == 403
        assert client.post(f"/clinical/evidence/{ev_id}/approve", headers=headers).status_code == 403
        assert client.post(f"/medications/governance/versions/{ver_id}/publish", headers=headers).status_code == 403

        # B3B Permission Intelligence reflects updated 0037 grants (6 grants for org_admin)
        b3b_admin = client.get("/roles/catalogue/organization_administrator/permissions", headers=headers)
        assert b3b_admin.status_code == 200
        assert b3b_admin.json()["summary"]["effective_granted_permissions"] == 6

        # D3: Governance reviewer can approve evidence & publish catalogue,
        # but CANNOT access /organization/overview or /roles/members (403)
        current_user_box["user"] = AuthenticatedUser(id=UUID(gov_uid), email="gov@b5b.org", role="authenticated")
        assert client.post(f"/clinical/evidence/{ev_id}/approve", headers=headers).status_code == 200
        assert client.post(f"/medications/governance/versions/{ver_id}/publish", headers=headers).status_code == 200
        assert client.get("/organization/overview", headers=headers).status_code == 403
        assert client.get("/roles/members", headers=headers).status_code == 403

        # D4 & D5: Pharmacist can read Rx documents & trigger prescription re-resolution,
        # but CANNOT mutate patient clinical conditions (patient.update -> 403)
        current_user_box["user"] = AuthenticatedUser(id=UUID(pharm_uid), email="pharm@b5b.org", role="authenticated")
        assert client.get(f"/patients/{pat_id}/documents", headers=headers).status_code == 200
        assert client.post(f"/patients/{pat_id}/prescription-jobs/{job_id}/resolve", headers=headers).status_code == 202
        assert client.post(
            f"/patients/{pat_id}/conditions",
            headers=headers,
            json={"condition_name": "CKD"},
        ).status_code == 403

        # D4: Intake staff can read documents & is blocked from prescription verification (403)
        current_user_box["user"] = AuthenticatedUser(id=UUID(intake_uid), email="intake@b5b.org", role="authenticated")
        assert client.get(f"/patients/{pat_id}/documents", headers=headers).status_code == 200
        assert client.post(
            f"/patients/{pat_id}/prescription-jobs/{job_id}/verification",
            headers=headers,
            json={"decision": "verified"},
        ).status_code == 403
    finally:
        app.dependency_overrides.clear()
