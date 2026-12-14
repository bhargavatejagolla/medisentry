# MediSentry — Phase 7.11: Advisory Lock Connection Integrity

**Baseline:** `91e41ec` (`origin/main`)  
**Scope:** Physical PostgreSQL connection ownership for session-level advisory locks in `backend/app/services/monitoring_worker.py`.

---

## 1. Original Failure Mode
In `91e41ec`, `run_monitoring_cycle()` opened a pooled `SessionLocal()` session, acquired `pg_try_advisory_lock(710202601)`, and then called `process_due_monitoring_schedules(..., auto_commit=True)`.
- Under SQLAlchemy connection pooling (`QueuePool`), `Session.commit()` ends the transaction and can return the underlying DBAPI connection to the pool.
- `_release_advisory_lock(db)` could then check out a **different** physical PostgreSQL connection from the pool, causing `pg_advisory_unlock(710202601)` to return `false` while the original pooled connection continued holding the session lock.

## 2. Corrected Connection Lifecycle ([monitoring_worker.py](file:///c:/Users/bharg/OneDrive/Documents/ztest/medisentry/backend/app/services/monitoring_worker.py))
When `session_factory` is bound to a SQLAlchemy `Engine` (including `SessionLocal`):
1. `conn = bound_engine.connect()` checks out an **externally owned physical connection**.
2. `_try_acquire_advisory_lock_on_conn(conn)` executes `SELECT pg_try_advisory_lock(710202601)` and commits the read transaction on `conn` while keeping `conn` checked out.
3. `db = Session(bind=conn, ...)` binds the ORM session to that external `conn`. Calling `db.commit()` and `db.close()` commits/closes the `Session` **without** returning `conn` to the pool.
4. In `finally:`, `_release_advisory_lock_on_conn(conn)` rolls back any uncommitted state and executes `SELECT pg_advisory_unlock(710202601)` + `conn.commit()` on **that exact same physical connection**, and `conn.close()` returns it to the pool only after unlocking.

## 3. Test Evidence ([test_phase7_11_lock_lifecycle.py](file:///c:/Users/bharg/OneDrive/Documents/ztest/medisentry/backend/tests/integration/test_phase7_11_lock_lifecycle.py))
- **SQLite `QueuePool` ownership test:** Verifies `db.connection().connection.dbapi_connection` identity is preserved across `db.commit()` and partial-failure rollback leaves zero persisted rows.
- **Live PostgreSQL `QueuePool` (`pool_size=3, max_overflow=0`) lifecycle test:**
  - Confirms `pg_backend_pid()` is identical before and after `db.commit()`.
  - Confirms a second independent connection from the pool immediately acquires `pg_try_advisory_lock(710202601)` after `run_monitoring_cycle` commits and exits.
  - Confirms `run_monitoring_cycle` skips cleanly (`skipped_lock_busy: True`) while another connection holds the lock.
  - Confirms an exception inside the cycle still releases the advisory lock so subsequent pooled connections acquire it cleanly.

## 4. Deployment Implications
- Multi-replica API deployments using PostgreSQL advisory locking no longer risk orphaned session locks across `QueuePool` checkouts.
- Non-`BYPASSRLS` dedicated worker role (`medisentry_worker`) remains a production deployment requirement as documented in [PHASE_7_10_RELIABILITY_AUDIT.md](file:///c:/Users/bharg/OneDrive/Documents/ztest/medisentry/docs/phase-7/PHASE_7_10_RELIABILITY_AUDIT.md).
