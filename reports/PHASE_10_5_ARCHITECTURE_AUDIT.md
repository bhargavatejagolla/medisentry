# Phase 10.5 — Master Architecture Audit (Baseline: `d00c3d2`)

## 1. Executive Summary
This audit inspects the latest MediSentry repository (`d00c3d2`, including Phases 1–9, 10.1–10.4, and Phase 11 seeding/landing updates) and live Supabase PostgreSQL schema (`0028_granular_roles`).

- **What is genuinely strong**:
  - **Database & RLS**: 72 SQLAlchemy ORM tables across 28 Alembic migrations (`0001`–`0028`), with `FORCE ROW LEVEL SECURITY` on clinical, prescription, longitudinal, and Phase 9 governance tables.
  - **Clinical & Intelligence Engines**: Deterministic safety engine (`app/engine/`, `app/clinical/`), Phase 4 medication catalogue & resolver (`app/medications/resolver/`), Phase 8 PaddleOCR/extraction & review events (`app/prescriptions/`), and Phase 9 entity extraction, calibrated ML ranker (HMAC-SHA256 signed + DB-backed `ActiveDeployedModel`), knowledge graph, evidence registry, and PII-quarantined feedback store.
  - **Isolated Competition Pipeline**: `backend/app/h4/` remains untouched and isolated.
- **What is partially implemented or disconnected**:
  - **Patient Portal & `patient_user_links`**: No `patient_user_links` table or `/portal` patient-facing UI exists yet.
  - **Split Evidence Registries**: `/safety` queries `clinical_sources` / `clinical_evidence` (`clinical_intelligence.py`), whereas `/intelligence` queries `evidence_sources` / `evidence_chunks` (`medication_intelligence.py`).
  - **Prescription Upload & OCR Worker**: Backend endpoints (`documents.py`, `prescriptions.py`) and `worker_runner` exist, but `SUPABASE_SECRET_KEY` is unset locally and `worker_runner` is not running by default.
  - **Role-Specific Entry Routing**: `/login/[portal]` exists, but post-login redirects to `/` rather than role-tailored home views (`/portal`, `/pharmacy`, `/clinical`).

## 2. Backend Inventory
- **API Routers (`backend/app/api/__init__.py`)**: `auth.py`, `roles.py`, `patients.py`, `clinical.py`, `medications.py`, `reconciliation.py`, `documents.py`, `prescriptions.py`, `catalogue.py`, `clinical_intelligence.py`, `medication_intelligence.py`, `assessments.py`, `alerts.py`, `workqueue.py`, `monitoring.py`, `dashboard.py`, `audit.py`, `observability.py`.
- **Authorization (`backend/app/authorization/`)**: `permissions.py` (`AuthorizationContext`, `require_permission`, `bind_rls_context`), `patient_access.py` (`patient_access_exists`, `require_patient_access`), `role_service.py` (`onboard_member_by_email`, `assign_role`, `revoke_role`, `update_membership_status`).
- **Tests (`backend/tests/`)**: 203 passing backend tests (+ 1 skipped `test_postgres_rls.py` when separate `RLS_TEST_*` URLs are unset), including live Supabase PostgreSQL RLS cross-tenant tests in `test_phase8_9_operational.py` and `test_phase9_hardening.py`.

## 3. Frontend Inventory (`frontend/`)
- **Routing & Auth**: Next.js 16.5.1 + `proxy.ts` Supabase JWT validation (`getClaims()`), `AuthProvider` (`lib/auth-context.tsx`), `apiRequest` (`lib/api.ts`) with Zod schema validation and `X-Organization-ID` header.
- **App Routes (`14` built routes)**: `/welcome`, `/login`, `/login/[portal]`, `/auth/callback`, `/`, `/patients`, `/patients/[id]`, `/patients/[id]/prescriptions/[jobId]/review`, `/medications`, `/safety`, `/workqueue`, `/alerts/[id]`, `/assessments/[id]`, `/monitoring`, `/intelligence`, `/settings`, `/components`.
- **Unimplemented Nav Item**: `/analytics` in `frontend/lib/navigation.ts` (`available: false`, `badge: "Planned"`).
