from __future__ import annotations

import argparse
import json
import logging
import signal
import time
from datetime import UTC, datetime
from typing import Any

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.prescriptions.worker import (
    claim_next_prescription_job,
    process_claimed_job,
    reclaim_stale_processing_jobs,
)

_logger = logging.getLogger("medisentry.rx_worker")


def run_worker_once(*, stale_seconds: int = 300) -> int:
    """Run a single crash-recovery + job-claim/process cycle."""
    with SessionLocal() as db:
        reclaimed = reclaim_stale_processing_jobs(db, stale_seconds=stale_seconds)
        claimed = claim_next_prescription_job(db)
        if claimed is None:
            return 0
        process_claimed_job(db, claimed)
        _logger.info(
            json.dumps(
                {
                    "event": "rx_worker_cycle",
                    "timestamp": datetime.now(UTC).isoformat(),
                    "reclaimed_stale": reclaimed,
                    "processed_job_id": claimed.id,
                    "final_status": claimed.status,
                }
            )
        )
        return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="MediSentry standalone prescription worker")
    parser.add_argument("--once", action="store_true", help="Process at most one cycle and exit")
    args = parser.parse_args(argv)

    settings = get_settings()
    running = True

    def _stop_handler(_signum: int, _frame: Any) -> None:
        nonlocal running
        running = False

    signal.signal(signal.SIGINT, _stop_handler)
    signal.signal(signal.SIGTERM, _stop_handler)

    if args.once:
        run_worker_once(stale_seconds=settings.prescription_worker_stale_seconds)
        return 0

    while running:
        try:
            processed = run_worker_once(stale_seconds=settings.prescription_worker_stale_seconds)
            if processed == 0:
                time.sleep(settings.prescription_worker_poll_seconds)
        except Exception as exc:
            _logger.error(
                json.dumps(
                    {
                        "event": "rx_worker_error",
                        "timestamp": datetime.now(UTC).isoformat(),
                        "error_type": type(exc).__name__,
                    }
                )
            )
            time.sleep(settings.prescription_worker_poll_seconds)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
