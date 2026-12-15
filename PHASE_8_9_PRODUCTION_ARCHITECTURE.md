# Phase 8.9.0 — Production Architecture Audit (`PHASE_8_9_PRODUCTION_ARCHITECTURE.md`)

**Baseline:** `main` at commit `89667a3` (Phase 8.8 Release Gate passed: 175 passed, 1 skipped, 160 mypy files clean, Next.js build passing).

---

## 1. Component Architecture Overview

| Layer | Technology / Module | Current Configuration | Operational Gap Identified for 8.9 |
|---|---|---|---|
| **Frontend** | Next.js 16.5.1 (App Router, Turbopack), TypeScript, Tailwind, Zod | `frontend/`, connects to FastAPI via `apiRequest` | Needs deployment/staging env documentation (`DEPLOYMENT.md`) |
| **Backend API** | FastAPI (`backend/app/main.py`), SQLAlchemy 2.x, Pydantic v2 | CORS configured via `Settings.cors_origins`; `/health`, `/health/db` | Needs `TrustedHostMiddleware`, security headers, global 500 sanitizer, and sliding-window rate limiting on upload/auth/resolution/AI routes |
| **Database** | PostgreSQL (Supabase) + SQLite local/test | Alembic migrations (`0001`–`0025`), RLS policies, `QueuePool` | Needs documented backup/restore, retention/deletion lifecycle, and migration rollback guide (`PHASE_8_9_DATA_GOVERNANCE.md`) |
| **Object Storage** | Supabase Storage private bucket `patient-documents` | Magic-byte, extension, MIME, 10 MB size, 1–20 PDF page checks, SHA-256 verification | Needs documented retention & deletion policy |
| **Background Workers** | `monitoring_worker.py` (lifespan), `prescriptions/worker.py` (CAS + `SKIP LOCKED`) | `monitoring_worker` runs in FastAPI lifespan; `prescriptions/worker.py` has retry/backoff | Needs background prescription worker loop + stale `processing` job recovery wired cleanly into lifespan (`PRESCRIPTION_WORKER_ENABLED`) |
| **Observability** | Python `logging` + `audit_events` | Basic logging; no correlation ID middleware or operational metrics endpoint | Needs privacy-safe structured JSON logging with `X-Request-ID`, plus `/observability/metrics` endpoint |
| **External APIs** | DrugSetu, openFDA, DailyMed, Groq | Optional; deterministic safety & review work offline without external APIs | Needs formal governance matrix (`RxNorm`, `FHIR R4` evaluation, licensing, rate limits, fallback rules) |
| **CI/CD** | `.github/workflows/ci.yml` | Existing CI workflow | Verify & harden automated checks, rollback procedure, and operational runbooks |

---

## 2. Phase 8.9 Execution Plan

1. **8.9.1 Security Hardening:** Add `allowed_hosts`, `TrustedHostMiddleware`, security response headers, sanitized unhandled exception handler, and sliding-window rate limiting on upload, auth, resolution, and AI endpoints.
2. **8.9.2 Data Governance:** Document backups, restore verification, retention, append-only audit preservation, and Alembic migration rollback (`PHASE_8_9_DATA_GOVERNANCE.md` & `DATA_GOVERNANCE.md`).
3. **8.9.3 Background Workers & Performance:** Add bounded prescription worker loop with stale-job recovery (`reclaim_stale_processing_jobs`), dead-letter handling (`failed` after `max_attempts`), and configurable concurrency/polling.
4. **8.9.4 Observability & Monitoring:** Add privacy-safe structured logging with `X-Request-ID` correlation IDs and `/observability/metrics` (upload, OCR, extraction, resolution, review, worker queue depth, AI fallback, failed jobs — zero PII).
5. **8.9.5 External Integrations:** Document DrugSetu, openFDA, DailyMed, RxNorm, and FHIR R4 governance, provenance, licensing, and offline fallback guarantees.
6. **8.9.6–8.9.7 CI/CD & Controlled Release Docs:** Verify `.github/workflows/ci.yml` and publish `README.md`, `DEPLOYMENT.md`, `SECURITY.md`, `API_DOCUMENTATION.md`, `DATA_GOVERNANCE.md`, `CLINICAL_LIMITATIONS.md`, `OPERATIONS_RUNBOOK.md`, and `PHASE_8_9_RELEASE_REPORT.md`.
