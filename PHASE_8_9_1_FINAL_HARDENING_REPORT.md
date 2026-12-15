# Phase 8.9.1 — Final Hardening Report (`PHASE_8_9_1_FINAL_HARDENING_REPORT.md`)

**Milestone:** Phase 8.9.1 — Final Hardening (7-Item Pre-Pilot Checklist)  
**Classification:** Controlled Demonstration / Supervised Pilot Foundation

---

## 1. Final Hardening Checklist Status

| # | Item | Status | Evidence & Remaining Prerequisite |
|---|---|---|---|
| **1** | **Process-local rate limiting** | **Documented** | `SlidingWindowRateLimiter` (`security_middleware.py`) is explicitly documented in `SECURITY.md` and `DEPLOYMENT.md` as single-instance demonstration only; multi-replica production deployments must enforce shared rate limits at the API gateway / reverse proxy. |
| **2** | **Separate prescription worker deployment** | **Implemented & Verified** | Added standalone `backend/app/prescriptions/worker_runner.py` (`python -m app.prescriptions.worker_runner`) with graceful `SIGINT`/`SIGTERM` handling and `reclaim_stale_processing_jobs`. Removed in-process prescription worker startup from `backend/app/main.py` lifespan. Verified via `test_8_9_1_worker_runner_once_empty_queue`. |
| **3** | **Tighten AI summary & question generation** | **Implemented & Verified** | `prescription_explainer.py` now generates `established_findings`, `uncertainties`, `clinician_review_questions`, and `limitations` **100% deterministically** from `pack`; Groq only generates a readability `summary` validated against expanded `_CLINICAL_ASSERTION_TERMS` and `_DRUG_SUFFIX_RE` in `safety_validator.py`. |
| **4** | **Benchmark limitations & clinical accuracy boundary** | **Documented** | `CLINICAL_LIMITATIONS.md` explicitly states `prescription-validation-v1` (12 synthetic samples, 94.44% med-name/dose accuracy on `basic`) is **not** general clinical accuracy, highlights the 2-column missed row and unexecuted Tesseract benchmark. Larger independent clinical holdout validation remains a pre-pilot requirement. |
| **5** | **Backup restoration & staging deployment** | **Documented / Pending Staging** | Runbook and Alembic rollback rules are documented in `DEPLOYMENT.md` and `PHASE_8_9_DATA_GOVERNANCE.md`. Live staging deployment and `pg_dump`/PITR restore drill require staging infrastructure. |
| **6** | **Live PostgreSQL RLS verification** | **Verified on Live Supabase** | `test_8_9_1_live_supabase_rls_policies_and_role_boundaries` executed against live Supabase PostgreSQL, confirming `relrowsecurity=true` and active `pg_policies` on `patients`, `patient_documents`, `prescription_processing_jobs`, and `prescription_review_events`, and verifying `authenticated` is non-superuser / `NOBYPASSRLS`. Note: dual-URL `test_postgres_rls.py` still skips unless `RLS_TEST_ADMIN_DATABASE_URL` + `RLS_TEST_APP_DATABASE_URL` are provided. |
| **7** | **Independent security review before real PHI pilot** | **Checklist Complete / External Audit Pending** | Internal Phase 8.8 & 8.9 security controls verified; an independent third-party security review is required before onboarding real patient data. |

---

## 2. Final Verification Results

- **Backend Pytest (`backend\.venv\Scripts\python.exe -m pytest -q`)**: **181 passed, 1 skipped** (70.11s). (1 skipped is `test_postgres_rls.py`, which requires separate `RLS_TEST_ADMIN_DATABASE_URL` and `RLS_TEST_APP_DATABASE_URL` credentials.)
- **Backend Strict Typecheck (`mypy --config-file pyproject.toml app`)**: **Success: no issues found in 163 source files**.
- **Frontend Typecheck & Production Build (`npx tsc --noEmit; npm run build`)**: **Passed** (Next.js 16.5.1, 11/11 routes).
- **HC-04 Isolation (`backend/app/h4/`)**: Untouched (`804b11b`).
