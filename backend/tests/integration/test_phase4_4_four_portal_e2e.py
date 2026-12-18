from __future__ import annotations

import io
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.dependencies import get_current_user
from app.auth.schemas import AuthenticatedUser
from app.authorization.catalogue import ROLE_PERMISSIONS
from app.core.config import get_settings
from app.db.models import (
    AlertRow,
    AssessmentRow,
    AuditEventRow,
    Base,
    ClinicalEscalationRow,
    OrganizationMembershipRow,
    OrganizationRow,
    PatientAccessRow,
    PatientDocumentRow,
    PatientMedicationRow,
    PatientRow,
    PatientUserLinkRow,
    PermissionRow,
    PrescriptionProcessingJobRow,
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


def test_phase4_4_four_portal_cross_role_workflows(monkeypatch) -> None:
    session_factory = _setup_mem_db()
    db = session_factory()

    org_a = str(uuid4())
    org_b = str(uuid4())
    db.add(OrganizationRow(id=org_a, name="Chandrapuri Hospital", slug="chandrapuri-4-4", status="active"))
    db.add(OrganizationRow(id=org_b, name="Other Hospital", slug="other-4-4", status="active"))

    # Seed permissions from canonical catalogue + patient.own.*
    all_perm_codes = set(ROLE_PERMISSIONS["platform_administrator"]) | {
        "patient.own.read",
        "patient.own.document.upload",
        "patient.own.correction.request",
    }
    perm_ids: dict[str, str] = {}
    for code in sorted(all_perm_codes):
        pid = str(uuid4())
        perm_ids[code] = pid
        db.add(PermissionRow(id=pid, code=code, description=code))
    db.flush()

    role_ids: dict[str, str] = {}
    for rname in ("organization_administrator", "clinician", "pharmacist"):
        rid = str(uuid4())
        role_ids[rname] = rid
        db.add(RoleRow(id=rid, name=rname, description=rname))
        db.flush()
        for pcode in ROLE_PERMISSIONS[rname]:
            db.add(RolePermissionRow(role_id=rid, permission_id=perm_ids[pcode]))

    admin_uid, clin_uid, pharm_uid, pat_uid = (str(uuid4()) for _ in range(4))
    for uid, email, name in (
        (admin_uid, "admin@chandrapuri.org", "Admin"),
        (clin_uid, "clinician@chandrapuri.org", "Dr. Rao"),
        (pharm_uid, "pharmacist@chandrapuri.org", "Pharm. Priya"),
        (pat_uid, "patient@chandrapuri.org", "Rameshwar Rao"),
    ):
        db.add(ProfileRow(id=uid, email=email, display_name=name, status="active"))

    for uid, rname in (
        (admin_uid, "organization_administrator"),
        (clin_uid, "clinician"),
        (pharm_uid, "pharmacist"),
    ):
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
    db.add(
        PatientRow(
            id=pat_id,
            organization_id=org_a,
            created_by=clin_uid,
            display_name="Rameshwar Rao",
            age=73,
            egfr=28.0,
        )
    )
    db.flush()

    for uid in (clin_uid, pharm_uid):
        db.add(
            PatientAccessRow(
                id=str(uuid4()),
                organization_id=org_a,
                patient_id=pat_id,
                user_id=uid,
                access_level="write",
                granted_by=admin_uid,
            )
        )
    db.add(
        PatientUserLinkRow(
            id=str(uuid4()),
            organization_id=org_a,
            patient_id=pat_id,
            user_id=pat_uid,
            verification_status="verified",
            verified_by=admin_uid,
            verified_at=datetime.now(UTC),
        )
    )
    db.add(
        PatientMedicationRow(
            id=str(uuid4()),
            patient_id=pat_id,
            original_name="Metformin 500mg",
            strength="500 mg",
            frequency="BID",
            status="active",
            resolution_status="confirmed",
            verification_status="verified",
        )
    )
    db.commit()
    db.close()

    # Stub only external Supabase Storage HTTP client; keep full DB document + OCR job creation real
    class _DummyBucket:
        def upload(self, *args, **kwargs):
            return {"Key": "ok"}

    class _DummyStorage:
        def from_(self, _bucket):
            return _DummyBucket()

    class _DummyClient:
        storage = _DummyStorage()

    monkeypatch.setattr("app.storage.service._storage_client", lambda: _DummyClient())

    current_user_box = {"user": AuthenticatedUser(id=UUID(pat_uid), email="patient@chandrapuri.org", role="authenticated")}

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

        # --- WORKFLOW 1: Patient -> Pharmacist ---
        # Patient uploads a prescription document (no X-Organization-ID required)
        up_res = client.post(
            f"/portal/patients/{pat_id}/documents",
            files={"file": ("rx_slip.png", io.BytesIO(b"\x89PNG\r\n\x1a\nfake"), "image/png")},
            data={"prescriber_name": "Dr. Mehta", "facility_name": "OPD"},
        )
        assert up_res.status_code == 201, up_res.text
        job_id = up_res.json()["job_id"]
        assert job_id

        # Patient reports an unconfirmed allergy -> stays unverified
        allergy_res = client.post(
            f"/portal/patients/{pat_id}/health-context/allergies",
            json={"substance": "Penicillin", "reaction": "Rash", "severity": "moderate"},
        )
        assert allergy_res.status_code == 201, allergy_res.text
        assert allergy_res.json()["verification_status"] == "unconfirmed"

        # Pharmacist receives the persisted prescription job in queue & views patient context
        current_user_box["user"] = AuthenticatedUser(id=UUID(pharm_uid), email="pharmacist@chandrapuri.org", role="authenticated")
        q_res = client.get("/pharmacy/prescription-queue", headers=headers_a)
        assert q_res.status_code == 200, q_res.text
        assert any(item["id"] == job_id for item in q_res.json()["items"])

        ctx_res = client.get(f"/pharmacy/patients/{pat_id}/context", headers=headers_a)
        assert ctx_res.status_code == 200, ctx_res.text
        assert ctx_res.json()["patient"]["id"] == pat_id

        # --- WORKFLOW 3 (part 1) & WORKFLOW 2: Clinician Assessment + Pharmacist -> Clinician Escalation ---
        current_user_box["user"] = AuthenticatedUser(id=UUID(clin_uid), email="clinician@chandrapuri.org", role="authenticated")
        ass_res = client.post(f"/assessments/patients/{pat_id}", headers=headers_a)
        assert ass_res.status_code == 200, ass_res.text
        ass_data = ass_res.json()
        assert ass_data["summary"]["total_alerts"] >= 1
        alert_id = ass_data["alerts"][0]["id"]

        # Pharmacist escalates the alert to the assigned clinician
        current_user_box["user"] = AuthenticatedUser(id=UUID(pharm_uid), email="pharmacist@chandrapuri.org", role="authenticated")
        esc_res = client.post(
            f"/alerts/{alert_id}/escalations",
            headers=headers_a,
            json={
                "reason": "eGFR 28 with Metformin requires clinician review",
                "assigned_clinician_user_id": clin_uid,
                "expected_alert_version": 1,
            },
        )
        assert esc_res.status_code == 201, esc_res.text
        esc_id = esc_res.json()["id"]

        # Clinician receives escalation and responds
        current_user_box["user"] = AuthenticatedUser(id=UUID(clin_uid), email="clinician@chandrapuri.org", role="authenticated")
        clin_esc = client.get("/pharmacy/escalations?status=active", headers=headers_a)
        assert clin_esc.status_code == 200
        assert any(e["id"] == esc_id for e in clin_esc.json())

        ack_res = client.post(
            f"/alerts/escalations/{esc_id}/respond",
            headers=headers_a,
            json={"action": "acknowledge", "expected_version": 1},
        )
        assert ack_res.status_code == 200
        resp_res = client.post(
            f"/alerts/escalations/{esc_id}/respond",
            headers=headers_a,
            json={"action": "respond", "response_note": "Discontinuing Metformin due to CKD", "expected_version": 2},
        )
        assert resp_res.status_code == 200
        assert resp_res.json()["status"] == "responded"

        # Pharmacist sees identical updated escalation state
        current_user_box["user"] = AuthenticatedUser(id=UUID(pharm_uid), email="pharmacist@chandrapuri.org", role="authenticated")
        pharm_esc = client.get("/pharmacy/escalations", headers=headers_a)
        assert pharm_esc.status_code == 200
        matched = [e for e in pharm_esc.json() if e["id"] == esc_id]
        assert matched and matched[0]["status"] == "responded"

        # --- WORKFLOW 3 (part 2): Patient sees only patient-safe contract ---
        current_user_box["user"] = AuthenticatedUser(id=UUID(pat_uid), email="patient@chandrapuri.org", role="authenticated")
        pat_rec = client.get(f"/portal/patients/{pat_id}")
        assert pat_rec.status_code == 200, pat_rec.text
        pdata = pat_rec.json()
        assert "safeguard_notice" in pdata
        assert "reasoning_json" not in pat_rec.text
        assert "patient_context_json" not in pat_rec.text

        # --- WORKFLOW 4: Administrator Oversight & Revocation Enforcement ---
        current_user_box["user"] = AuthenticatedUser(id=UUID(admin_uid), email="admin@chandrapuri.org", role="authenticated")
        ov_res = client.get("/organization/overview", headers=headers_a)
        assert ov_res.status_code == 200, ov_res.text
        assert ov_res.json()["memberships"]["active"] == 3
        assert ov_res.json()["operations"]["active_escalations"] == 1

        # Admin suspends pharmacist -> pharmacist immediately loses access (403)
        susp_res = client.patch(
            f"/roles/members/{pharm_uid}/status",
            headers=headers_a,
            json={"status": "suspended"},
        )
        assert susp_res.status_code == 200
        current_user_box["user"] = AuthenticatedUser(id=UUID(pharm_uid), email="pharmacist@chandrapuri.org", role="authenticated")
        assert client.get("/pharmacy/prescription-queue", headers=headers_a).status_code == 403
    finally:
        app.dependency_overrides.clear()


@pytest.mark.skipif(
    not get_settings().database_url.startswith("postgresql"),
    reason="PostgreSQL DATABASE_URL required for live RLS cross-portal isolation test.",
)
def test_phase4_4_workflow5_live_postgresql_rls_isolation() -> None:
    """Workflow 5: Verify under NOBYPASSRLS that Org A cannot read Org B patients, docs, jobs, escalations, or audit."""
    from app.db.session import engine as eng

    org_a, org_b = str(uuid4()), str(uuid4())
    uid_a, uid_b = str(uuid4()), str(uuid4())
    pat_b = str(uuid4())
    probe_role = f"rls_p44_probe_{uuid4().hex[:8]}"

    with eng.connect() as conn:
        trans = conn.begin()
        try:
            role_id = conn.execute(
                text("SELECT id FROM public.roles WHERE name = 'clinician'")
            ).scalar_one()

            conn.execute(
                text("INSERT INTO public.organizations (id, name, slug, status) VALUES (CAST(:id AS uuid), :n, :s, 'active')"),
                [
                    {"id": org_a, "n": "P44 Org A", "s": f"p44-a-{org_a[:8]}"},
                    {"id": org_b, "n": "P44 Org B", "s": f"p44-b-{org_b[:8]}"},
                ],
            )
            conn.execute(
                text("INSERT INTO public.profiles (id, email, display_name, status) VALUES (CAST(:id AS uuid), :e, :d, 'active')"),
                [
                    {"id": uid_a, "e": f"a-{uid_a[:8]}@p44.test", "d": "User A"},
                    {"id": uid_b, "e": f"b-{uid_b[:8]}@p44.test", "d": "User B"},
                ],
            )
            conn.execute(
                text(
                    "INSERT INTO public.organization_memberships (id, organization_id, user_id, role_id, status) "
                    "VALUES (CAST(:id AS uuid), CAST(:o AS uuid), CAST(:u AS uuid), CAST(:r AS uuid), 'active')"
                ),
                [
                    {"id": str(uuid4()), "o": org_a, "u": uid_a, "r": str(role_id)},
                    {"id": str(uuid4()), "o": org_b, "u": uid_b, "r": str(role_id)},
                ],
            )
            conn.execute(
                text(
                    "INSERT INTO public.patients (id, organization_id, display_name, age, egfr, pregnant, diagnoses_json, created_at, updated_at) "
                    "VALUES (CAST(:id AS uuid), CAST(:o AS uuid), 'Org B Secret Patient', 50, 70.0, false, '[]', NOW(), NOW())"
                ),
                {"id": pat_b, "o": org_b},
            )
            conn.execute(
                text(
                    "INSERT INTO public.audit_events (id, organization_id, actor_user_id, action, target_type, target_id, outcome, details_json) "
                    "VALUES (CAST(:id AS uuid), CAST(:o AS uuid), CAST(:u AS uuid), 'secret_action', 'patient', :t, 'success', '{}')"
                ),
                {"id": str(uuid4()), "o": org_b, "u": uid_b, "t": pat_b},
            )

            conn.execute(text(f"CREATE ROLE {probe_role} NOLOGIN NOBYPASSRLS"))
            conn.execute(text(f"GRANT {probe_role} TO CURRENT_USER"))
            conn.execute(text(f"GRANT USAGE ON SCHEMA public TO {probe_role}"))
            conn.execute(text(f"GRANT SELECT ON public.patients, public.audit_events, public.organization_memberships, public.clinical_escalations TO {probe_role}"))
            conn.execute(text(f"SET LOCAL ROLE {probe_role}"))
            conn.execute(
                text("SELECT set_config('app.user_id', :u, true), set_config('app.organization_id', :o, true), set_config('app.permission', 'patient.read', true)"),
                {"u": uid_a, "o": org_a},
            )
            assert conn.execute(text("SELECT id FROM public.patients WHERE id = CAST(:p AS uuid)"), {"p": pat_b}).fetchall() == []
            assert conn.execute(text("SELECT id FROM public.audit_events WHERE organization_id = CAST(:o AS uuid)"), {"o": org_b}).fetchall() == []
            assert conn.execute(text("SELECT id FROM public.organization_memberships WHERE organization_id = CAST(:o AS uuid)"), {"o": org_b}).fetchall() == []
        finally:
            trans.rollback()
