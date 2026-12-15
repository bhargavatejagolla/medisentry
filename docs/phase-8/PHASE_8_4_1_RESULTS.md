# Phase 8.4.1 — Hardening Results

## Fixes Implemented
1. **Therapeutic Interchangeability (`candidate_mapper.py`):** Removed conditional interchangeability promotion; `therapeutically_interchangeable` is unconditionally `False` for OCR-driven candidate matching.
2. **Ingredient Composition Semantics (`schemas.py`, `candidate_mapper.py`):** Replaced `"compatible"` / `ingredient_composition_verified=True` with `"partial_ingredient_match"` (`ingredient_composition_verified=False`) and explicit combination-product warnings when multiple ingredients exist.
3. **Defensive Provenance Parsing (`input_builder.py`):** Hardened `_load_field_map()` to distinguish structured provenance, legacy drafts (`bbox_json is None`), and malformed JSON/types/statuses (`malformed_provenance_payload` -> `needs_review`).
4. **Worker Retry Safety & Idempotency (`worker.py`):** Added `_classify_worker_exception` (`OCRProviderError`, `OperationalError`/`DBAPIError`/`IntegrityError`/`TimeoutError`/`ConnectionError`), `compute_retry_backoff_seconds`, and extraction-existence check so retries after extraction do not duplicate `PrescriptionExtractionRow` versions.
5. **Non-Blocking Resolution API (`api/prescriptions.py`):** Converted `POST /patients/{patient_id}/prescription-jobs/{job_id}/resolve` to queue asynchronous resolution (`202 Accepted`, `status="queued"`) gated by least-privilege `patient.update` permission.
6. **Regression Tests (`test_phase8_resolution.py`):** Added unit/integration coverage for all fixes above.
