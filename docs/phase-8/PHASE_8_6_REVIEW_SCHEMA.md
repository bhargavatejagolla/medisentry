# Phase 8.6 — Review Event Schema (`prescription_review_events`)

- **Migration:** `0025_phase8_review_events` adds `prescription_review_events` with `UNIQUE (job_id, event_version)` for optimistic concurrency, partial unique index `uq_prescription_review_events_idem` for idempotent retries, and append-only patient-level RLS (`SELECT`, `INSERT`, `no_update`, `no_delete`).
