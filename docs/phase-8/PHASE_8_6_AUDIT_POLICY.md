# Phase 8.6 — Audit & Concurrency Policy

- Original OCR columns (`medication_name`, `strength`, ..., `raw_line_text`, `bbox_json`) are never overwritten; corrections update `final_*` and append an immutable `PrescriptionReviewEventRow` + `AuditEventRow`.
- Optimistic concurrency (`expected_event_version` + `UNIQUE (job_id, event_version)`) returns `409 Conflict` on stale edits; `idempotency_key` prevents duplicate events on retries.
