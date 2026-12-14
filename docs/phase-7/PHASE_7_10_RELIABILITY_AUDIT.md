# MediSentry — Phase 7.10: Production Reliability & Security Hardening Audit

**Baseline:** `5011685` (`origin/main`)  
**Scope:** Monitoring worker coordination, worker DB security, sanitized operational visibility, crash recovery, Clinical Risk Diff regression coverage, and release verification. `backend/app/h4/` remains untouched.

---

## 1. Existing Behavior Audited
- `start_monitoring_worker()` previously ran an unconditional `asyncio` loop inside FastAPI `lifespan` without cross-replica lock coordination.
- `run_monitoring_cycle()` previously stored raw `str(exc)` in `WorkerState.last_error`, which `/monitoring/overview` exposed to authenticated users.
- `process_due_monitoring_schedules()` queries `MonitoringScheduleRow` and inserts `ReassessmentRequestRow` using `SessionLocal`.

## 2. Identified Defects & Security Risks
1. **Multi-replica duplicate scheduling:** Running multiple Uvicorn workers or container replicas would start independent scheduler loops concurrently.
2. **Raw exception exposure:** `str(exc)` on SQLAlchemy/PostgreSQL errors can contain connection strings, table/column names, or internal host details.
3. **RLS / role privilege gap:** `SessionLocal` connects via `DATABASE_URL` (`postgres` role with `usebypassrls = True` in current `.env`). While `MonitoringScheduleRow` and `ReassessmentRequestRow` have `FORCE ROW LEVEL SECURITY`, a `BYPASSRLS` connection bypasses RLS.

## 3. Architecture Decisions & Implemented Changes
1. **Single-Worker Coordination ([monitoring_worker.py](file:///c:/Users/bharg/OneDrive/Documents/ztest/medisentry/backend/app/services/monitoring_worker.py)):**
   - Added PostgreSQL session-level advisory locking (`pg_try_advisory_lock(710202601)` / `pg_advisory_unlock(710202601)`).
   - If a replica crashes while holding the lock, PostgreSQL automatically releases the session advisory lock when the connection drops so another replica can take ownership.
   - If `pg_try_advisory_lock` returns `False`, the cycle increments `skipped_lock_busy_count` and exits cleanly.
   - Single-worker deployment alternative: set `MONITORING_WORKER_ENABLED=false` on API replicas and run one dedicated worker process with `MONITORING_WORKER_ENABLED=true`.
2. **Sanitized Operational Visibility ([monitoring_worker.py](file:///c:/Users/bharg/OneDrive/Documents/ztest/medisentry/backend/app/services/monitoring_worker.py), [monitoring/page.tsx](file:///c:/Users/bharg/OneDrive/Documents/ztest/medisentry/frontend/app/monitoring/page.tsx)):**
   - Replaced raw `last_error` with explicit states (`disabled`, `starting`, `running`, `failing`, `stopped`), `last_heartbeat_at`, `last_error_code` (`database_unavailable`, `integrity_conflict`, `database_error`, `unexpected_worker_error`), and safe clinician-facing `last_error_message`.
   - Internal logs emit only `[code=... type=...]` without credentials, connection strings, or patient PHI.
3. **Reliability, Recovery & Clinical Risk Diff Regression Suite ([test_phase7_10_reliability.py](file:///c:/Users/bharg/OneDrive/Documents/ztest/medisentry/backend/tests/integration/test_phase7_10_reliability.py)):**
   - Verified lock contention skipping, DB outage error sanitization, recovery on healthy cycle, restart idempotency, async task cancellation shutdown, and full Risk Diff clinical matrix (missing eGFR, incomplete context, identity correction, evidence/rule shifts, clinician-confirmed resolution, and multiplicity uncertainty).

## 4. Migration Details
- No new schema migration was required for 7.10 (database remains at Alembic head `0022_phase7_pending_idx`).

## 5. Test & Verification Evidence
- **Backend `mypy app`:** Verified across all `109` source files (`0` errors).
- **Backend `pytest -q`:** Includes `test_phase7_10_reliability.py` alongside all Phase 1–7 unit, migration, and integration tests.
- **Skipped test:** `tests/integration/test_postgres_rls.py` skips unless `RLS_TEST_ADMIN_DATABASE_URL` and a non-`BYPASSRLS` `RLS_TEST_APP_DATABASE_URL` are explicitly configured; live PostgreSQL RLS was verified separately using `SET LOCAL ROLE authenticated` inside a rolled-back transaction.
- **Live PostgreSQL advisory lock:** Verified `pg_try_advisory_lock` / `pg_advisory_unlock` against live Supabase PostgreSQL.
- **Frontend:** `npm run typecheck` and `npm run build` (`11` routes).

## 6. Remaining Limitations
- `DATABASE_URL` in local `.env` connects as `postgres` (`usebypassrls = True`); production deployments should provision a dedicated least-privilege non-`BYPASSRLS` database role (`medisentry_worker`) with scoped `SELECT/INSERT/UPDATE` grants on `monitoring_schedules`, `reassessment_requests`, and `audit_events`.
- Clinical rule/evidence validity still requires qualified clinical governance sign-off before real patient-care deployment.

## 7. Deployment Instructions
1. Run `alembic upgrade head` (`0022_phase7_pending_idx`) and `alembic check`.
2. For multi-replica API deployments, either rely on PostgreSQL advisory locking (`DATABASE_URL` pointing to PostgreSQL) or set `MONITORING_WORKER_ENABLED=false` on web replicas and run one dedicated worker instance.
3. Configure `MONITORING_POLL_INTERVAL_SECONDS` (default `60`, minimum `10`).
