from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security_middleware import SlidingWindowRateLimiter
from app.db.models import (
    Base,
    OrganizationRow,
    PatientDocumentRow,
    PatientRow,
    PrescriptionProcessingJobRow,
    ProfileRow,
)
from app.main import app
from app.prescriptions.worker import reclaim_stale_processing_jobs


def _mem_db() -> Session:
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)()


def test_8_9_1_security_headers_and_trusted_host() -> None:
    client = TestClient(app)
    ok = client.get("/health")
    assert ok.status_code == 200
    assert ok.headers.get("x-content-type-options") == "nosniff"
    assert ok.headers.get("x-frame-options") == "DENY"
    assert ok.headers.get("referrer-policy") == "strict-origin-when-cross-origin"
    assert ok.headers.get("x-request-id")

    bad_host = client.get("/health", headers={"host": "evil.attacker.example"})
    assert bad_host.status_code == 400


def test_8_9_1_rate_limiter_sliding_window() -> None:
    rl = SlidingWindowRateLimiter()
    assert rl.allow("upload", "10.0.0.1", max_requests=2, window_seconds=60)[0] is True
    assert rl.allow("upload", "10.0.0.1", max_requests=2, window_seconds=60)[0] is True
    allowed, retry_after = rl.allow("upload", "10.0.0.1", max_requests=2, window_seconds=60)
    assert allowed is False
    assert retry_after >= 1


def test_8_9_3_reclaim_stale_processing_jobs() -> None:
    db = _mem_db()
    org_id, uid, pid, did, did2 = str(uuid4()), str(uuid4()), str(uuid4()), str(uuid4()), str(uuid4())
    db.add(OrganizationRow(id=org_id, name="Ops Clinic", slug=f"ops-{org_id[:8]}", status="active"))
    db.add(ProfileRow(id=uid, email="ops@clinic.org", display_name="Ops", status="active"))
    db.add(PatientRow(id=pid, organization_id=org_id, created_by=uid, display_name="Test P", age=50))
    for doc_id_val in (did, did2):
        db.add(
            PatientDocumentRow(
                id=doc_id_val,
                organization_id=org_id,
                patient_id=pid,
                uploaded_by=uid,
                bucket_id="patient-documents",
                object_path=f"{org_id}/{pid}/{doc_id_val}_rx.png",
                original_filename="rx.png",
                content_type="image/png",
                size_bytes=128,
                sha256_hex="a" * 64,
                status="active",
            )
        )
    stale_time = datetime.now(UTC) - timedelta(minutes=15)
    j_recover = PrescriptionProcessingJobRow(
        id=str(uuid4()),
        organization_id=org_id,
        patient_id=pid,
        document_id=did,
        requested_by=uid,
        status="processing",
        attempt_count=1,
        started_at=stale_time,
    )
    j_dead = PrescriptionProcessingJobRow(
        id=str(uuid4()),
        organization_id=org_id,
        patient_id=pid,
        document_id=did2,
        requested_by=uid,
        status="processing",
        attempt_count=3,
        started_at=stale_time,
    )
    db.add_all([j_recover, j_dead])
    db.commit()

    count = reclaim_stale_processing_jobs(db, stale_seconds=300, max_attempts=3)
    assert count == 2
    db.refresh(j_recover)
    db.refresh(j_dead)
    assert j_recover.status == "queued"
    assert j_recover.error_code == "WORKER_CRASH_RECOVERED"
    assert j_dead.status == "failed"
    assert j_dead.error_code == "DEAD_LETTER_MAX_ATTEMPTS"


def test_8_9_4_observability_metrics_requires_auth() -> None:
    client = TestClient(app)
    resp = client.get("/observability/metrics")
    assert resp.status_code == 401


def test_8_9_1_live_supabase_rls_policies_and_role_boundaries() -> None:
    """Verify live Supabase PostgreSQL has RLS enabled & policies active on core clinical tables."""
    from sqlalchemy import text
    from app.core.config import get_settings

    db_url = get_settings().database_url
    if not db_url.startswith("postgresql"):
        return

    eng = create_engine(db_url, pool_pre_ping=True)
    try:
        with eng.begin() as conn:
            rls_tables = conn.execute(
                text(
                    "SELECT relname, relrowsecurity FROM pg_class "
                    "WHERE relnamespace = 'public'::regnamespace "
                    "AND relname IN ('patients', 'patient_documents', 'prescription_processing_jobs', 'prescription_review_events')"
                )
            ).all()
            rls_map = {str(name): bool(enabled) for name, enabled in rls_tables}
            assert rls_map == {
                "patients": True,
                "patient_documents": True,
                "prescription_processing_jobs": True,
                "prescription_review_events": True,
            }
            policy_count = conn.execute(
                text(
                    "SELECT count(*) FROM pg_policies WHERE schemaname = 'public' "
                    "AND tablename IN ('patients', 'patient_documents', 'prescription_processing_jobs', 'prescription_review_events')"
                )
            ).scalar()
            assert int(policy_count or 0) >= 4

            conn.execute(text("SET LOCAL ROLE authenticated"))
            role_info = conn.execute(
                text("SELECT current_user, r.rolsuper, r.rolbypassrls FROM pg_roles r WHERE r.rolname = current_user")
            ).one()
            assert role_info[0] == "authenticated"
            assert role_info[1] is False and role_info[2] is False
    finally:
        eng.dispose()


def test_8_9_1_live_supabase_cross_tenant_rls_behavior() -> None:
    """Execute actual cross-tenant reads & writes on live Supabase PostgreSQL under a non-owner NOBYPASSRLS role."""
    from sqlalchemy import text
    from sqlalchemy.exc import ProgrammingError
    from app.core.config import get_settings
    from app.db.models import (
        OrganizationMembershipRow,
        PatientAccessRow,
        PrescriptionReviewEventRow,
        RoleRow,
    )

    db_url = get_settings().database_url
    if not db_url.startswith("postgresql"):
        return

    eng = create_engine(db_url, pool_pre_ping=True)
    org_a, org_b, role_id = str(uuid4()), str(uuid4()), str(uuid4())
    user_a, user_b = str(uuid4()), str(uuid4())
    pat_a, pat_b = str(uuid4()), str(uuid4())
    doc_a, doc_b = str(uuid4()), str(uuid4())
    job_a, job_b = str(uuid4()), str(uuid4())
    ev_a, ev_b = str(uuid4()), str(uuid4())
    mem_a, mem_b, acc_a, acc_b = str(uuid4()), str(uuid4()), str(uuid4()), str(uuid4())

    try:
        with Session(eng) as admin:
            admin.add(RoleRow(id=role_id, name=f"rls_ct_{role_id[:6]}", description="RLS Cross-Tenant"))
            for uid in (user_a, user_b):
                admin.add(ProfileRow(id=uid, email=f"rls-{uid[:8]}@test.org", display_name="RLS User", status="active"))
            for oid, slug in ((org_a, f"rls-a-{org_a[:8]}"), (org_b, f"rls-b-{org_b[:8]}")):
                admin.add(OrganizationRow(id=oid, name="RLS Clinic", slug=slug, status="active"))
            admin.flush()
            admin.add(OrganizationMembershipRow(id=mem_a, organization_id=org_a, user_id=user_a, role_id=role_id, status="active"))
            admin.add(OrganizationMembershipRow(id=mem_b, organization_id=org_b, user_id=user_b, role_id=role_id, status="active"))
            admin.add(PatientRow(id=pat_a, organization_id=org_a, created_by=user_a, display_name="Pat A", age=60))
            admin.add(PatientRow(id=pat_b, organization_id=org_b, created_by=user_b, display_name="Pat B", age=61))
            admin.flush()
            admin.add(PatientAccessRow(id=acc_a, organization_id=org_a, patient_id=pat_a, user_id=user_a, access_level="write", granted_by=user_a))
            admin.add(PatientAccessRow(id=acc_b, organization_id=org_b, patient_id=pat_b, user_id=user_b, access_level="write", granted_by=user_b))
            for did, oid, pid, uid in ((doc_a, org_a, pat_a, user_a), (doc_b, org_b, pat_b, user_b)):
                admin.add(
                    PatientDocumentRow(
                        id=did, organization_id=oid, patient_id=pid, uploaded_by=uid,
                        bucket_id="patient-documents", object_path=f"{oid}/{pid}/{did}_rx.png",
                        original_filename="rx.png", content_type="image/png", size_bytes=128,
                        sha256_hex="b" * 64, status="active",
                    )
                )
            admin.flush()
            for jid, oid, pid, did, uid in ((job_a, org_a, pat_a, doc_a, user_a), (job_b, org_b, pat_b, doc_b, user_b)):
                admin.add(
                    PrescriptionProcessingJobRow(
                        id=jid, organization_id=oid, patient_id=pid, document_id=did,
                        requested_by=uid, status="needs_review", attempt_count=1,
                    )
                )
            admin.flush()
            for eid, oid, pid, jid, uid in ((ev_a, org_a, pat_a, job_a, user_a), (ev_b, org_b, pat_b, job_b, user_b)):
                admin.add(
                    PrescriptionReviewEventRow(
                        id=eid, organization_id=oid, patient_id=pid, job_id=jid,
                        reviewer_id=uid, event_type="field_review", field_name="frequency",
                        event_version=1,
                    )
                )
            admin.commit()

        with eng.connect() as conn:
            trans = conn.begin()
            try:
                probe_role = f"rls_probe_{uuid4().hex[:8]}"
                conn.execute(text(f"CREATE ROLE {probe_role} NOLOGIN NOBYPASSRLS"))
                conn.execute(text(f"GRANT {probe_role} TO CURRENT_USER"))
                conn.execute(text(f"GRANT USAGE ON SCHEMA public TO {probe_role}"))
                conn.execute(
                    text(
                        f"GRANT SELECT, INSERT, UPDATE ON public.patients, public.patient_documents, "
                        f"public.prescription_processing_jobs, public.prescription_review_events, "
                        f"public.patient_access TO {probe_role}"
                    )
                )
                conn.execute(text(f"SET LOCAL ROLE {probe_role}"))
                r_info = conn.execute(
                    text("SELECT current_user, r.rolsuper, r.rolbypassrls FROM pg_roles r WHERE r.rolname = current_user")
                ).one()
                assert r_info[0] == probe_role and r_info[1] is False and r_info[2] is False

                # Authenticate as User A -> read own records OK, User B records invisible
                conn.execute(
                    text("SELECT set_config('app.user_id', :u, true), set_config('app.organization_id', :o, true), set_config('app.permission', 'document.read', true)"),
                    {"u": user_a, "o": org_a},
                )
                assert conn.execute(text("SELECT id FROM public.patients WHERE id = CAST(:id AS uuid)"), {"id": pat_a}).first() is not None
                assert conn.execute(text("SELECT id FROM public.patient_documents WHERE id = CAST(:id AS uuid)"), {"id": doc_a}).first() is not None
                assert conn.execute(text("SELECT id FROM public.prescription_processing_jobs WHERE id = CAST(:id AS uuid)"), {"id": job_a}).first() is not None
                assert conn.execute(text("SELECT id FROM public.prescription_review_events WHERE id = CAST(:id AS uuid)"), {"id": ev_a}).first() is not None

                assert conn.execute(text("SELECT id FROM public.patients WHERE id = CAST(:id AS uuid)"), {"id": pat_b}).first() is None
                assert conn.execute(text("SELECT id FROM public.patient_documents WHERE id = CAST(:id AS uuid)"), {"id": doc_b}).first() is None
                assert conn.execute(text("SELECT id FROM public.prescription_processing_jobs WHERE id = CAST(:id AS uuid)"), {"id": job_b}).first() is None
                assert conn.execute(text("SELECT id FROM public.prescription_review_events WHERE id = CAST(:id AS uuid)"), {"id": ev_b}).first() is None

                # User A write attempt against User B patient & review event blocked
                conn.execute(
                    text("SELECT set_config('app.user_id', :u, true), set_config('app.organization_id', :o, true), set_config('app.permission', 'patient.update', true)"),
                    {"u": user_a, "o": org_a},
                )
                upd_b = conn.execute(text("UPDATE public.patients SET age = 99 WHERE id = CAST(:id AS uuid)"), {"id": pat_b})
                assert upd_b.rowcount == 0

                conn.execute(text("SAVEPOINT sp_ins"))
                try:
                    conn.execute(
                        text(
                            "INSERT INTO public.prescription_review_events (id, organization_id, patient_id, job_id, reviewer_id, event_type, event_version) "
                            "VALUES (CAST(:id AS uuid), CAST(:o AS uuid), CAST(:p AS uuid), CAST(:j AS uuid), CAST(:u AS uuid), 'field_review', 2)"
                        ),
                        {"id": str(uuid4()), "o": org_b, "p": pat_b, "j": job_b, "u": user_a},
                    )
                    raise AssertionError("Cross-tenant review event insert should have been rejected by RLS")
                except ProgrammingError:
                    conn.execute(text("ROLLBACK TO SAVEPOINT sp_ins"))

                # Reverse: Authenticate as User B -> read own records OK, User A records invisible, write to pat_a blocked
                conn.execute(
                    text("SELECT set_config('app.user_id', :u, true), set_config('app.organization_id', :o, true), set_config('app.permission', 'document.read', true)"),
                    {"u": user_b, "o": org_b},
                )
                assert conn.execute(text("SELECT id FROM public.patients WHERE id = CAST(:id AS uuid)"), {"id": pat_b}).first() is not None
                assert conn.execute(text("SELECT id FROM public.patient_documents WHERE id = CAST(:id AS uuid)"), {"id": doc_b}).first() is not None
                assert conn.execute(text("SELECT id FROM public.prescription_processing_jobs WHERE id = CAST(:id AS uuid)"), {"id": job_b}).first() is not None
                assert conn.execute(text("SELECT id FROM public.prescription_review_events WHERE id = CAST(:id AS uuid)"), {"id": ev_b}).first() is not None

                assert conn.execute(text("SELECT id FROM public.patients WHERE id = CAST(:id AS uuid)"), {"id": pat_a}).first() is None
                assert conn.execute(text("SELECT id FROM public.patient_documents WHERE id = CAST(:id AS uuid)"), {"id": doc_a}).first() is None
                assert conn.execute(text("SELECT id FROM public.prescription_processing_jobs WHERE id = CAST(:id AS uuid)"), {"id": job_a}).first() is None
                assert conn.execute(text("SELECT id FROM public.prescription_review_events WHERE id = CAST(:id AS uuid)"), {"id": ev_a}).first() is None

                upd_a = conn.execute(text("UPDATE public.patients SET age = 99 WHERE id = CAST(:id AS uuid)"), {"id": pat_a})
                assert upd_a.rowcount == 0
            finally:
                trans.rollback()
    finally:
        with eng.begin() as cleanup:
            cleanup.execute(text("DELETE FROM prescription_review_events WHERE id IN (CAST(:a AS uuid), CAST(:b AS uuid))"), {"a": ev_a, "b": ev_b})
            cleanup.execute(text("DELETE FROM prescription_processing_jobs WHERE id IN (CAST(:a AS uuid), CAST(:b AS uuid))"), {"a": job_a, "b": job_b})
            cleanup.execute(text("DELETE FROM patient_documents WHERE id IN (CAST(:a AS uuid), CAST(:b AS uuid))"), {"a": doc_a, "b": doc_b})
            cleanup.execute(text("DELETE FROM patient_access WHERE id IN (CAST(:a AS uuid), CAST(:b AS uuid))"), {"a": acc_a, "b": acc_b})
            cleanup.execute(text("DELETE FROM patients WHERE id IN (CAST(:a AS uuid), CAST(:b AS uuid))"), {"a": pat_a, "b": pat_b})
            cleanup.execute(text("DELETE FROM organization_memberships WHERE id IN (CAST(:a AS uuid), CAST(:b AS uuid))"), {"a": mem_a, "b": mem_b})
            cleanup.execute(text("DELETE FROM organizations WHERE id IN (CAST(:a AS uuid), CAST(:b AS uuid))"), {"a": org_a, "b": org_b})
            cleanup.execute(text("DELETE FROM profiles WHERE id IN (CAST(:a AS uuid), CAST(:b AS uuid))"), {"a": user_a, "b": user_b})
            cleanup.execute(text("DELETE FROM roles WHERE id = CAST(:id AS uuid)"), {"id": role_id})
        eng.dispose()


def test_8_9_1_worker_runner_once_empty_queue(monkeypatch: object) -> None:
    from app.prescriptions import worker_runner

    db = _mem_db()

    class _Ctx:
        def __enter__(self) -> Session:
            return db

        def __exit__(self, *_args: object) -> None:
            return None

    monkeypatch.setattr(worker_runner, "SessionLocal", lambda: _Ctx())  # type: ignore[attr-defined]
    assert worker_runner.run_worker_once() == 0
