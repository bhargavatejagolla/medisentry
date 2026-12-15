# Phase 8.4 — Prescription Medication Identity Resolution Architecture

## 1. Package Boundaries (`backend/app/prescriptions/resolution/`)
- `input_builder.py` — Constructs `BuiltResolverQuery` strictly from confirmed (`status == "extracted"`) Phase 8.3 fields; never substitutes dose for strength or infers route from dosage form.
- `candidate_mapper.py` — Maps Phase 4 `ResolvedCandidate` into `PrescriptionResolvedCandidate` with independent dimension comparisons (`strength`, `dosage_form`, `route`, `release_characteristic`, `ingredient_composition`) and `therapeutically_interchangeable`.
- `policy.py` — Enforces prescription-specific safety boundaries (`confirmed_automatically` -> `candidate`, attribute mismatches -> `needs_review`, `requires_clinician_review = True`).
- `adapter.py` — Coordinates query building, `resolve_medication_against_catalogue` (`include_unverified_aliases=False`), mapping, and safety policy.
- `service.py` — Idempotently persists `PrescriptionResolutionSnapshot` to `PrescriptionMedicationDraftRow.candidates_json` while keeping `resolved_concept_id`, `resolved_product_id`, and `final_*` fields `None` and `review_status = "pending"`.
- `worker.py` — Atomic job claiming (`claim_next_prescription_job`) + OCR → Extraction → Resolution orchestration (`process_claimed_job`) with bounded retries and sanitized errors.
