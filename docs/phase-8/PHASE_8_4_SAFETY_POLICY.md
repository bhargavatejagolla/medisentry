# Phase 8.4 — Prescription Identity Safety Policy

1. **No Automatic Confirmation:** Phase 4's `confirmed_automatically` is always downgraded to `prescription_resolution_status = "candidate"` with `requires_clinician_review = True` and `review_status = "pending"`.
2. **No Silent Patient Medication Mutation:** `resolved_concept_id`, `resolved_product_id`, and `final_*` remain `None`, and zero `PatientMedicationRow` records are created or modified during Phase 8.4.
3. **Strict Input Hygiene:** Uncertain, unreadable, or conflicting medication names are never passed to the resolver (`resolver_outcome = "not_invoked_uncertain_name"`).
4. **Alias & Catalogue Governance:** Unverified aliases are excluded (`include_unverified_aliases=False`); rejected aliases produce `rejected`; missing active published catalogue versions produce `needs_review`.
5. **Non-Interchangeability Guard:** `therapeutically_interchangeable` is `False` whenever any attribute mismatches, is missing, or ingredient composition is unverified.
