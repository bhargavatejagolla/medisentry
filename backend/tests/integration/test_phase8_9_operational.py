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
