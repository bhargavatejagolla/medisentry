# Phase 8.4 — Candidate & Resolution Snapshot Schema (`schema_version = "8.4.0"`)

## 1. `PrescriptionResolutionSnapshot` (`schemas.py`)
- `schema_version`: `"8.4.0"`, `resolver_version`: `"phase4_v1"`
- `draft_id`, `extraction_id`, `catalogue_version_id`
- `resolver_input_text`, `included_fields`, `excluded_fields`
- `resolver_outcome` (raw Phase 4 outcome) vs `prescription_resolution_status` (`candidate | ambiguous | unmatched | rejected | needs_review`)
- `requires_clinician_review`: always `True`
- `review_reasons`, `top_confidence`, `candidates` (`list[PrescriptionResolvedCandidate]`), `resolved_at`, `explanation`

## 2. `CandidateComparisonDimensions`
Exposes `name_alias_match`, `brand_generic_identity`, `ingredient_composition`, `strength_comparison`, `dosage_form_comparison`, `route_comparison`, `release_comparison`, and `catalogue_evidence_status` independently so high name similarity never masks a strength, form, route, or release mismatch.
