# Phase 9.0 — Shared Medication Intelligence Contracts (`PHASE_9_0_SHARED_CONTRACTS.md`)

All four Phase 9 workstreams (**9.1 Entity**, **9.2 ML Ranking**, **9.3 Burden**, **9.4 Knowledge Graph**) must share one canonical identity and provenance contract so they never disagree on what a medication represents.

---

## 1. `MedicationIdentity` (Shared Across 9.1–9.4)

- `product_id: str | None` — Catalogue product UUID (`medication_products.id`)
- `clinical_concept_id: str | None` — Catalogue concept UUID (`medication_concepts.id`)
- `ingredient_ids: list[str]` — Active ingredient UUIDs (`medication_ingredients.id`)
- `brand_name: str | None`
- `product_name: str | None`
- `ingredients: list[IngredientComponent]` — Each with `name`, `amount`, `unit`, `salt_form`, `provenance`
- `strength_text: str | None` / `concentration_text: str | None`
- `dosage_form: str | None`
- `route: str | None` *(explicitly `None` if not documented — never inferred from dosage form)*
- `release_characteristic: str | None`
- `manufacturer: str | None`
- `catalogue_version_id: str | None`
- `source_provenance: str` — e.g. `"prescription_ocr_draft"`, `"catalogue_verified"`, `"clinician_confirmed"`
- `verification_status: Literal["extracted", "normalized", "catalogue_verified", "clinician_confirmed", "uncertain"]`

---

## 2. `MedicationIntelligenceResult` (Unified Response Contract)

- `medication_identity: MedicationIdentity`
- `candidate_rankings: list[RankedCandidateResult]` *(raw_score, calibrated_probability, rank, contradiction_flags, missing_attributes)*
- `ambiguity_status: Literal["strong_candidate", "multiple_plausible", "insufficient_evidence", "hard_contradiction", "no_candidate"]`
- `abstention_reason: str | None`
- `missing_attributes: list[str]`
- `identity_conflicts: list[IdentityConflict]`
- `graph_relationships: list[GraphEdgeSummary]` *(each edge carrying `evidence_id`, `source_name`, `version`, `review_status`)*
- `burden_indicators: list[BurdenIndicator]` *(from 9.3, when patient context is supplied)*
- `evidence_references: list[ReferencePassage]`
- `catalogue_version: str | None`
- `entity_model_version: str`
- `ranking_model_version: str`
- `graph_version: str | None`
- `generated_at: str`

> **Invariant:** A missing or uncertain result is represented explicitly via `ambiguity_status` and `missing_attributes` — never as an empty, safe, or confirmed result.
