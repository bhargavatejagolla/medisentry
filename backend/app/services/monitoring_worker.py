"""Background monitoring worker with dedicated-connection advisory lock, retry/backoff & sanitized status."""
from __future__ import annotations

import asyncio
import contextlib
import logging
import os
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Connection, Engine, text
from sqlalchemy.exc import IntegrityError, OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session

from ..db.session import SessionLocal
from .monitoring_service import process_due_monitoring_schedules

logger = logging.getLogger(__name__)

_ADVISORY_LOCK_KEY = 710202601


@dataclass
class WorkerState:
    state: str = "stopped"  # disabled | starting | running | failing | stopped
    running: bool = False
    interval_seconds: int = 60
    total_runs: int = 0
    total_created_requests: int = 0
    skipped_lock_busy_count: int = 0
    consecutive_failures: int = 0
    last_heartbeat_at: str | None = None
    last_run_at: str | None = None
    last_success_at: str | None = None
    last_error_code: str | None = None
    last_error_message: str | None = None


_state = WorkerState()
_task: asyncio.Task[None] | None = None
_in_flight_task: asyncio.Task[dict[str, Any]] | None = None
_stop_event: asyncio.Event | None = None


def _classify_error(exc: Exception) -> tuple[str, str]:
    if isinstance(exc, OperationalError):
        return (
            "database_unavailable",
            "Monitoring database temporarily unavailable; retrying automatically.",
        )
    if isinstance(exc, IntegrityError):
        return (
            "integrity_conflict",
            "Concurrent monitoring update detected; will retry on next cycle.",
        )
    if isinstance(exc, SQLAlchemyError):
        return (
            "database_error",
            "Monitoring cycle encountered a database error; retrying automatically.",
        )
    return (
        "unexpected_worker_error",
        "Monitoring cycle failed unexpectedly; retrying automatically.",
    )


def get_worker_status() -> dict[str, Any]:
    """Return sanitized operational status safe for authenticated clinicians."""
    return {
        "state": _state.state,
        "running": _state.running,
        "interval_seconds": _state.interval_seconds,
        "total_runs": _state.total_runs,
        "total_created_requests": _state.total_created_requests,
        "skipped_lock_busy_count": _state.skipped_lock_busy_count,
        "consecutive_failures": _state.consecutive_failures,
        "last_heartbeat_at": _state.last_heartbeat_at,
        "last_run_at": _state.last_run_at,
        "last_success_at": _state.last_success_at,
        "last_error_code": _state.last_error_code,
        "last_error_message": _state.last_error_message,
    }


def _try_acquire_advisory_lock_on_conn(conn: Connection) -> bool:
    if conn.dialect.name == "postgresql":
        acquired = conn.execute(
            text("SELECT pg_try_advisory_lock(:key)"),
            {"key": _ADVISORY_LOCK_KEY},
        ).scalar()
        conn.commit()
        return bool(acquired)
    return True


def _release_advisory_lock_on_conn(conn: Connection) -> None:
    if conn.dialect.name != "postgresql":
        return
    unlocked = False
    try:
        with contextlib.suppress(Exception):
            conn.rollback()
        res = conn.execute(
            text("SELECT pg_advisory_unlock(:key)"),
            {"key": _ADVISORY_LOCK_KEY},
        ).scalar()
        conn.commit()
        unlocked = bool(res)
    except Exception as exc:
        logger.warning(
            "Advisory lock unlock failed [type=%s]; invalidating connection",
            type(exc).__name__,
        )
    if not unlocked:
        with contextlib.suppress(Exception):
            conn.invalidate()


def _try_acquire_advisory_lock(db: Session) -> bool:
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        acquired = db.execute(
            text("SELECT pg_try_advisory_lock(:key)"),
            {"key": _ADVISORY_LOCK_KEY},
        ).scalar()
        return bool(acquired)
    return True


def _release_advisory_lock(db: Session) -> None:
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        with contextlib.suppress(Exception):
            db.execute(
                text("SELECT pg_advisory_unlock(:key)"),
                {"key": _ADVISORY_LOCK_KEY},
            )


def run_monitoring_cycle(
    session_factory: Callable[[], Session] = SessionLocal,
    *,
    lock_acquirer: Callable[[Session], bool] | None = None,
    lock_releaser: Callable[[Session], None] | None = None,
    cycle_fn: Callable[[Session], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Execute one coordinated, idempotent due-schedule pass preserving physical connection ownership."""
    now_iso = datetime.now(UTC).isoformat()
    _state.last_run_at = now_iso
    _state.last_heartbeat_at = now_iso
    _state.total_runs += 1

    process_fn = cycle_fn or (
        lambda s: process_due_monitoring_schedules(s, context=None, auto_commit=True)
    )

    # Prefer an externally managed physical Connection whenever session_factory is bound to an Engine,
    # so Session.commit() never returns the lock-holding connection to the pool before unlock.
    bound_engine: Engine | None = getattr(session_factory, "kw", {}).get("bind")
    if isinstance(bound_engine, Engine) and lock_acquirer is None and lock_releaser is None:
        conn: Connection | None = None
        db: Session | None = None
        locked = False
        try:
            conn = bound_engine.connect()
            locked = _try_acquire_advisory_lock_on_conn(conn)
            if not locked:
                _state.skipped_lock_busy_count += 1
                return {
                    "skipped_lock_busy": True,
                    "created_requests": 0,
                    "processed_schedules": 0,
                    "reused_requests": 0,
                }

            db = Session(
                bind=conn,
                autoflush=False,
                autocommit=False,
                expire_on_commit=False,
            )
            res = process_fn(db)
            _state.total_created_requests += int(res.get("created_requests", 0))
            _state.consecutive_failures = 0
            _state.last_success_at = datetime.now(UTC).isoformat()
            _state.last_error_code = None
            _state.last_error_message = None
            if _state.running:
                _state.state = "running"
            return res
        except Exception as exc:
            if db is not None:
                with contextlib.suppress(Exception):
                    db.rollback()
            err_code, safe_msg = _classify_error(exc)
            _state.consecutive_failures += 1
            _state.last_error_code = err_code
            _state.last_error_message = safe_msg
            _state.state = "failing"
            logger.warning(
                "Monitoring worker cycle failed [code=%s type=%s]",
                err_code,
                type(exc).__name__,
            )
            return {
                "error_code": err_code,
                "created_requests": 0,
                "processed_schedules": 0,
                "reused_requests": 0,
            }
        finally:
            if db is not None:
                with contextlib.suppress(Exception):
                    db.close()
            if conn is not None:
                if locked:
                    _release_advisory_lock_on_conn(conn)
                with contextlib.suppress(Exception):
                    conn.close()

    # Fallback for custom/mocked session factories in unit tests
    acquire = lock_acquirer or _try_acquire_advisory_lock
    release = lock_releaser or _release_advisory_lock
    db = session_factory()
    locked = False
    try:
        locked = acquire(db)
        if not locked:
            _state.skipped_lock_busy_count += 1
            return {
                "skipped_lock_busy": True,
                "created_requests": 0,
                "processed_schedules": 0,
                "reused_requests": 0,
            }

        res = process_fn(db)
        _state.total_created_requests += int(res.get("created_requests", 0))
        _state.consecutive_failures = 0
        _state.last_success_at = datetime.now(UTC).isoformat()
        _state.last_error_code = None
        _state.last_error_message = None
        if _state.running:
            _state.state = "running"
        return res
    except Exception as exc:
        with contextlib.suppress(Exception):
            db.rollback()
        err_code, safe_msg = _classify_error(exc)
        _state.consecutive_failures += 1
        _state.last_error_code = err_code
        _state.last_error_message = safe_msg
        _state.state = "failing"
        logger.warning(
            "Monitoring worker cycle failed [code=%s type=%s]",
            err_code,
            type(exc).__name__,
        )
        return {
            "error_code": err_code,
            "created_requests": 0,
            "processed_schedules": 0,
            "reused_requests": 0,
        }
    finally:
        if locked:
            release(db)
        with contextlib.suppress(Exception):
            db.close()


async def _worker_loop(
    interval_seconds: int,
    cycle_runner: Callable[[], dict[str, Any]] = run_monitoring_cycle,
) -> None:
    global _in_flight_task, _stop_event
    _state.running = True
    _state.state = "running"
    _state.interval_seconds = interval_seconds
    _stop_event = asyncio.Event()
    try:
        while _state.running and not _stop_event.is_set():
            _state.last_heartbeat_at = datetime.now(UTC).isoformat()
            _in_flight_task = asyncio.create_task(asyncio.to_thread(cycle_runner))
            try:
                await asyncio.shield(_in_flight_task)
            finally:
                _in_flight_task = None
            if not _state.running or _stop_event.is_set():
                break
            backoff = min(300, interval_seconds * (2 ** min(_state.consecutive_failures, 3)))
            wait_secs = backoff if _state.consecutive_failures > 0 else interval_seconds
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(_stop_event.wait(), timeout=wait_secs)
    except asyncio.CancelledError:
        pass
    finally:
        _state.running = False
        _state.state = "stopped"
        _stop_event = None


def start_monitoring_worker() -> None:
    global _task
    if os.getenv("PYTEST_CURRENT_TEST"):
        _state.state = "disabled"
        return
    if os.getenv("MONITORING_WORKER_ENABLED", "true").lower() in ("0", "false", "no"):
        _state.state = "disabled"
        return
    if _task is not None and not _task.done():
        return
    _state.state = "starting"
    interval = max(10, int(os.getenv("MONITORING_POLL_INTERVAL_SECONDS", "60")))
    _task = asyncio.create_task(_worker_loop(interval))


async def stop_monitoring_worker(grace_timeout_seconds: float = 10.0) -> None:
    global _task
    _state.running = False
    if _stop_event is not None:
        _stop_event.set()
    if _in_flight_task is not None and not _in_flight_task.done():
        with contextlib.suppress(TimeoutError, asyncio.CancelledError, Exception):
            await asyncio.wait_for(asyncio.shield(_in_flight_task), timeout=grace_timeout_seconds)
    if _task is not None:
        if not _task.done():
            _task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await _task
        _task = None
    _state.state = "stopped"
