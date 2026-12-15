# MediSentry API Documentation (`API_DOCUMENTATION.md`)

All `/api/v1` (and mounted router) endpoints require a valid Supabase JWT (`Authorization: Bearer <token>`) and active organization membership unless noted.

## Core Health & Observability
- `GET /health` — Public liveness & reference version.
- `GET /health/db` — Authenticated DB connectivity check.
- `GET /observability/metrics` — Authenticated (`audit.read`) privacy-safe worker, queue, and resolution metrics.

## Patient Documents & Prescription Intelligence
- `POST /patients/{patient_id}/documents` — Upload PDF/JPEG/PNG (max 10 MB, 1–20 PDF pages, magic-byte checked).
- `GET /patients/{patient_id}/documents/{document_id}/download` — Short-lived signed URL (`document.read`).
- `POST /patients/{patient_id}/documents/{document_id}/prescription-jobs` — Enqueue OCR/extraction/resolution job (supports `idempotency_key`).
- `GET /patients/{patient_id}/prescription-jobs/{job_id}/review` — Full clinician review workspace (`current_event_version`, drafts, reconciliation analysis, blockers).
- `GET /patients/{patient_id}/prescription-jobs/{job_id}/review/history` — Append-only review event timeline.
- `PATCH /patients/{patient_id}/prescription-jobs/{job_id}/drafts/{draft_id}/fields/{field_name}` — Accept/correct/mark unreadable field (`expected_event_version`, `expected_extraction_version`).
- `POST /patients/{patient_id}/prescription-jobs/{job_id}/drafts/{draft_id}/candidate` — Select/reject/mark unresolved medication candidate.
- `POST /patients/{patient_id}/prescription-jobs/{job_id}/drafts/{draft_id}/decision` — Approve/reject/clarify draft.
- `POST /patients/{patient_id}/prescription-jobs/{job_id}/verification` — Final clinician verification (`approved` / `rejected` / `needs_reupload`).
- `POST /patients/{patient_id}/prescription-jobs/{job_id}/request-reupload` — Request document re-upload.
- `POST /patients/{patient_id}/prescription-jobs/{job_id}/reconciliation-analysis` — Run deterministic prescription reconciliation.
- `POST /patients/{patient_id}/prescription-jobs/{job_id}/ai-explanation` — Generate evidence-bound AI draft explanation (with deterministic fallback).
