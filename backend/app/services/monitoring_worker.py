"""Background monitoring worker for due reassessment schedules with retry & status tracking."""
from __future__ import annotations

import asyncio
import contextlib
import logging
import os
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from ..db.session import SessionLocal
from .monitoring_service import process_due_monitoring_schedules

logger = logging.getLogger(__name__)


@dataclass
class WorkerState:
    running: bool = False
    interval_seconds: int = 60
    total_runs: int = 0
    total_created_requests: int = 0
    consecutive_failures: int = 0
    last_run_at: str | None = None
    last_success_at: str | None = None
    last_error: str | None = None


_state = WorkerState()
_task: asyncio.Task[None] | None = None


def get_worker_status() -> dict[str, Any]:
    return {
        "running": _state.running,
        "interval_seconds": _state.interval_seconds,
        "total_runs": _state.total_runs,
        "total_created_requests": _state.total_created_requests,
        "consecutive_failures": _state.consecutive_failures,
        "last_run_at": _state.last_run_at,
        "last_success_at": _state.last_success_at,
        "last_error": _state.last_error,
    }


def run_monitoring_cycle(session_factory: Callable[[], Session] = SessionLocal) -> dict[str, Any]:
    """Execute one idempotent due-schedule pass in an isolated DB session."""
    now_iso = datetime.now(UTC).isoformat()
    _state.last_run_at = now_iso
    _state.total_runs += 1
    db = session_factory()
    try:
        res = process_due_monitoring_schedules(db, context=None, auto_commit=True)
        _state.total_created_requests += int(res.get("created_requests", 0))
        _state.consecutive_failures = 0
        _state.last_success_at = datetime.now(UTC).isoformat()
        _state.last_error = None
        return res
    except Exception as exc:
        db.rollback()
        _state.consecutive_failures += 1
        _state.last_error = str(exc)
        logger.warning("Monitoring worker cycle failed: %s", exc)
        return {"error": str(exc), "created_requests": 0, "processed_schedules": 0, "reused_requests": 0}
    finally:
        db.close()


async def _worker_loop(interval_seconds: int) -> None:
    _state.running = True
    _state.interval_seconds = interval_seconds
    try:
        while _state.running:
            await asyncio.to_thread(run_monitoring_cycle)
            backoff = min(300, interval_seconds * (2 ** min(_state.consecutive_failures, 3)))
            await asyncio.sleep(backoff if _state.consecutive_failures > 0 else interval_seconds)
    except asyncio.CancelledError:
        pass
    finally:
        _state.running = False


def start_monitoring_worker() -> None:
    global _task
    if os.getenv("PYTEST_CURRENT_TEST"):
        return
    if os.getenv("MONITORING_WORKER_ENABLED", "true").lower() in ("0", "false", "no"):
        return
    if _task is not None and not _task.done():
        return
    interval = max(10, int(os.getenv("MONITORING_POLL_INTERVAL_SECONDS", "60")))
    _task = asyncio.create_task(_worker_loop(interval))


async def stop_monitoring_worker() -> None:
    global _task
    _state.running = False
    if _task is not None:
        _task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await _task
        _task = None
