# Phase 8.4 — Test Strategy

- **Integration & Safety Tests (`backend/tests/integration/test_phase8_resolution.py`):**
  - **Demo 1 (Correct Identity):** Brand/generic match (`Glycomet 500 mg`) returns ranked catalogue candidates with strength/form/route/release comparisons and `catalogue_version_id`.
  - **Demo 2 (Dangerous Near-Match):** `Inj Metformin 500 mg IV` vs `Metformin 500mg Tablet Oral` flags `dosage_form_comparison="mismatch"`, `route_comparison="mismatch"`, `therapeutically_interchangeable=False`, and `needs_review`.
  - **Demo 3 (Uncertainty):** Missing strength (`Tab Metformin OD`), uncertain low-OCR name (`0.30`), missing catalogue version, rejected alias, and unverified alias all preserve uncertainty without guessing.
  - **Demo 4 (Human Control):** `confirmed_automatically` from Phase 4 downgrades to `candidate`, leaves `resolved_concept_id`/`resolved_product_id`/`final_*` `None`, `review_status="pending"`, and creates zero `PatientMedicationRow` records.
  - **Worker & Security:** Atomic `claim_next_prescription_job`, retryable `OCRProviderError` recovery, permanent failure after `max_attempts`, idempotent re-resolution, and patient isolation (`404`).
