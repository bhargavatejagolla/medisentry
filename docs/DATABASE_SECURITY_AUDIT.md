# MediSentry — Phase 2.0 Database & Security Audit

**Status:** Phase 2.0 Complete (Static audit & migration plan; no DB/app code modified)  
**Scope:** Backend persistence (`backend/app/db/`), services, API routes, and security posture

---

## 1. Current State Verified on Workspace
- **Tables** (`backend/app/db/models.py`): `patients`, `patient_medications`, `assessments`, `alerts` (with `ON DELETE CASCADE` foreign keys).
- **Session & Lifecycle** (`backend/app/db/session.py`, `main.py`): Synchronous SQLAlchemy 2.0 engine defaulting to `sqlite:///./medisentry.db`; `init_db()` calls `Base.metadata.create_all()`. No Alembic migration history yet.
- **Security & Auth**: No Supabase Auth JWT verification, no `organization_id` / patient ownership, no RLS policies, no Storage policies, and no append-only audit log yet.
- **Tests**: `pytest` (23 passing) exercises SQLite in-memory persistence, clinical engine rules, and dashboard aggregation.

---

## 2. Locked Pre-Phase 2.1 Decisions
1. **Tenancy Scope**: **One clinic / organization initially**, with `organization_id` included in the schema from the start so multiple independent clinics/organizations can be added safely later.
2. **Existing Data**: **Synthetic / hackathon test data only** (no real patient PHI).
3. **Migration Strategy**: Additive, reversible Alembic migrations + nullable ownership columns → controlled backfill → FastAPI JWT + RBAC + patient authorization → RLS & Storage isolation → append-only `audit_events`.

---

## 3. Phase 2 Sub-Phase Sequence
- **2.0** Database & security audit (**Done**)
- **2.1** Supabase development project & connectivity check
- **2.2** PostgreSQL schema design (ERD & constraints)
- **2.3** SQLAlchemy model updates (preserving pure Python `engine/`)
- **2.4** Alembic baseline & additive migrations
- **2.5** Supabase Auth / JWT verification in FastAPI
- **2.6** Roles & permissions (`clinician`, `pharmacist`, `patient`, `admin`)
- **2.7** Patient-level authorization & isolation tests
- **2.8** Row-Level Security (RLS) policies
- **2.9** Private Supabase Storage for prescription uploads
- **2.10** Append-only `audit_events` logging
- **2.11** End-to-end security & regression verification
