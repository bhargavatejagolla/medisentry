from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import QueuePool

from app.core.config import get_settings
from app.db.models import (
    Base,
    MonitoringScheduleRow,
    OrganizationMembershipRow,
    OrganizationRow,
    PatientRow,
    ProfileRow,
    ReassessmentRequestRow,
    RoleRow,
)
from app.services import monitoring_worker

_LOCK_KEY = monitoring_worker._ADVISORY_LOCK_KEY


def _pg_url() -> str | None:
    url = get_settings().database_url
    return url if url.startswith("postgresql") else None


def test_sqlite_pooled_session_preserves_physical_connection_across_commit(tmp_path: Path) -> None:
    db_file = tmp_path / "pool_test.db"
    eng = create_engine(
        f"sqlite:///{db_file}",
        poolclass=QueuePool,
        pool_size=2,
        max_overflow=0,
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=eng)
    factory = sessionmaker(bind=eng, autoflush=False, autocommit=False, expire_on_commit=False)

    observed_raw_ids: list[int] = []

    def _cycle_check(db: Session) -> dict[str, int]:
        c_before = db.connection().connection.dbapi_connection
        observed_raw_ids.append(id(c_before))
        db.commit()
        c_after = db.connection().connection.dbapi_connection
        observed_raw_ids.append(id(c_after))
        return {"processed_schedules": 0, "created_requests": 0, "reused_requests": 0}

    try:
        res = monitoring_worker.run_monitoring_cycle(factory, cycle_fn=_cycle_check)
        assert res["created_requests"] == 0
        assert len(observed_raw_ids) == 2
        assert observed_raw_ids[0] == observed_raw_ids[1]

        # Exception inside cycle rolls back and does not leak checked-out connection
        def _boom(db: Session) -> dict[str, int]:
            db.add(OrganizationRow(id=str(uuid4()), name="Rollback Org", slug=f"rb-{uuid4().hex[:6]}", status="active"))
            db.flush()
            raise RuntimeError("simulated partial failure")

        res_err = monitoring_worker.run_monitoring_cycle(factory, cycle_fn=_boom)
        assert res_err["error_code"] == "unexpected_worker_error"

        verify = factory()
        try:
            assert verify.query(OrganizationRow).count() == 0
        finally:
            verify.close()
    finally:
        eng.dispose()


@pytest.mark.skipif(_pg_url() is None, reason="PostgreSQL DATABASE_URL required for live pooled advisory lock test.")
def test_live_postgres_pooled_advisory_lock_lifecycle() -> None:
    url = _pg_url()
    assert url is not None
    eng = create_engine(url, poolclass=QueuePool, pool_size=3, max_overflow=0, pool_pre_ping=True)
    factory = sessionmaker(bind=eng, autoflush=False, autocommit=False, expire_on_commit=False)

    pids: list[int] = []

    def _commit_cycle(db: Session) -> dict[str, int]:
        pid1 = int(db.execute(text("SELECT pg_backend_pid()")).scalar() or 0)
        db.commit()
        pid2 = int(db.execute(text("SELECT pg_backend_pid()")).scalar() or 0)
        pids.extend([pid1, pid2])
        return {"processed_schedules": 0, "created_requests": 0, "reused_requests": 0}

    try:
        # 1. Commit during cycle preserves exact pg_backend_pid and releases lock afterward
        res = monitoring_worker.run_monitoring_cycle(factory, cycle_fn=_commit_cycle)
        assert res["created_requests"] == 0
        assert len(pids) == 2 and pids[0] == pids[1] and pids[0] > 0

        # A second independent connection from the pool MUST be able to acquire the lock now
        with eng.connect() as c2:
            assert c2.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": _LOCK_KEY}).scalar() is True
            c2.commit()

            # 2. While c2 holds the lock, another worker cycle skips cleanly
            res_busy = monitoring_worker.run_monitoring_cycle(factory, cycle_fn=_commit_cycle)
            assert res_busy.get("skipped_lock_busy") is True

            c2.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": _LOCK_KEY})
            c2.commit()

        # 3. Exception during cycle MUST still release the advisory lock
        def _failing_cycle(_db: Session) -> dict[str, int]:
            raise RuntimeError("simulated worker crash")

        res_fail = monitoring_worker.run_monitoring_cycle(factory, cycle_fn=_failing_cycle)
        assert res_fail["error_code"] == "unexpected_worker_error"

        with eng.connect() as c3:
            assert c3.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": _LOCK_KEY}).scalar() is True
            c3.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": _LOCK_KEY})
            c3.commit()
    finally:
        eng.dispose()


def test_unlock_failure_invalidates_connection_and_graceful_shutdown_waits_for_inflight() -> None:
    import asyncio
    import threading

    # 1. Simulate unlock failure on PostgreSQL connection -> conn.invalidate() MUST be called
    class _FakeDialect:
        name = "postgresql"

    class _FakeConn:
        dialect = _FakeDialect()
        invalidated = False
        rolled_back = False

        def rollback(self) -> None:
            self.rolled_back = True

        def execute(self, *_args: object, **_kwargs: object) -> None:
            raise RuntimeError("unlock network drop")

        def commit(self) -> None:
            pass

        def invalidate(self) -> None:
            self.invalidated = True

    fake_conn = _FakeConn()
    monitoring_worker._release_advisory_lock_on_conn(fake_conn)  # type: ignore[arg-type]
    assert fake_conn.rolled_back is True
    assert fake_conn.invalidated is True

    # 2. Simulate unlock returning False -> conn.invalidate() MUST also be called
    class _FalseResult:
        def scalar(self) -> bool:
            return False

    class _FalseUnlockConn(_FakeConn):
        def execute(self, *_args: object, **_kwargs: object) -> _FalseResult:  # type: ignore[override]
            return _FalseResult()

    false_conn = _FalseUnlockConn()
    monitoring_worker._release_advisory_lock_on_conn(false_conn)  # type: ignore[arg-type]
    assert false_conn.invalidated is True

    # 3. Graceful shutdown waits for in-flight cycle to finish before stopping
    entered = threading.Event()
    release_cycle = threading.Event()
    finished = {"ok": False}

    def _slow_cycle() -> dict[str, int]:
        entered.set()
        release_cycle.wait(timeout=3.0)
        finished["ok"] = True
        return {"created_requests": 0, "processed_schedules": 0, "reused_requests": 0}

    async def _run_shutdown() -> None:
        monitoring_worker._task = asyncio.create_task(
            monitoring_worker._worker_loop(60, cycle_runner=_slow_cycle)
        )
        while not entered.is_set():
            await asyncio.sleep(0.01)
        stop_task = asyncio.create_task(monitoring_worker.stop_monitoring_worker(grace_timeout_seconds=5.0))
        await asyncio.sleep(0.05)
        # In-flight cycle hasn't been released yet, so finished is still False
        assert finished["ok"] is False
        release_cycle.set()
        await stop_task
        assert finished["ok"] is True
        assert monitoring_worker.get_worker_status()["state"] == "stopped"

    asyncio.run(_run_shutdown())
