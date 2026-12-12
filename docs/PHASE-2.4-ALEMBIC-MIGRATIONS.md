# Phase 2.4 — Alembic Migration System

## Architecture
- `backend/alembic.ini` & `backend/migrations/env.py` — Loads `app.db.models.Base.metadata` and `DATABASE_URL` with `compare_type=True` and SQLite batch mode.
- `backend/migrations/versions/0001_legacy_schema_baseline.py` — Frozen 4-table baseline (`patients`, `patient_medications`, `assessments`, `alerts`).
- `backend/migrations/versions/526cae5891a2_expand_clinical_orm_schema.py` — Reviewed additive expansion to the full 33-table clinical ORM graph.
- `backend/scripts/migrate_database.py` — Safe bootstrap/adoption helper (handles empty DB, exact 4-table legacy DB, or existing Alembic DB; rejects partial/unrecognized schemas).
- `backend/app/main.py` — Removed automatic `create_all()` from startup lifespan.

## Commands
```powershell
cd backend
.venv\Scripts\python.exe scripts/migrate_database.py
.venv\Scripts\python.exe -m alembic current
.venv\Scripts\python.exe -m alembic check
```
