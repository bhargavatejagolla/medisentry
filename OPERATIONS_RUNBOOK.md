# MediSentry Operations Runbook (`OPERATIONS_RUNBOOK.md`)

## 1. Health & Observability Endpoints
- `GET /health`: Liveness check + reference version (`200 OK`).
- `GET /health/db`: Authenticated database connectivity check (`200 OK` / `503 Database unavailable`).
- `GET /observability/metrics`: Authenticated (`audit.read`) organization-scoped operational metrics (worker status, queue depth, job failure rate, resolution uncertainty rate, active documents — zero PII).

## 2. Common Failure Scenarios & Recovery
- **Stuck `processing` Prescription Jobs:** `reclaim_stale_processing_jobs` automatically re-queues jobs stuck beyond `prescription_worker_stale_seconds` (up to `3` attempts) or marks them `failed` (`DEAD_LETTER_MAX_ATTEMPTS`).
- **Groq API Outage / Rate Limit / Validation Failure:** `generate_prescription_explanation` automatically falls back to `deterministic_fallback` (`validation_passed=True`) with `fallback_reason` recorded; deterministic reconciliation findings are unaffected.
- **Storage Download / SHA-256 Mismatch:** `worker.py` marks the job `failed` (`DOCUMENT_VALIDATION_ERROR` / `TRANSIENT_INFRASTRUCTURE_ERROR`) with a sanitized message; clinician can use **Request Re-upload**.
- **Rate Limit (`429`):** Clients should respect the `Retry-After` response header.
