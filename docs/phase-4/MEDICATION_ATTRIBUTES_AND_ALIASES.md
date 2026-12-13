# MediSentry — Phase 4.6 & 4.7: Product Attribute & Alias Intelligence

## Phase 4.6 — Strength, Dosage Form & Route Intelligence

- **Controlled Terminology (`dosage_form_terms`, `route_terms`, `release_characteristic_terms`)**: canonical terms with synonyms and provenance (`source_asserted` vs `inferred_keyword` vs `unknown`). Unspecified release mechanisms stay `unknown` rather than defaulting to `immediate_release`.
- **Unit Registry & Deterministic Normalization (`backend/app/medications/attributes/`)**:
  - `unit_registry.py`: controlled dimensional units (`mcg`, `mg`, `g`, `kg`, `mL`, `L`, `IU`, `units`, `%`, `mEq`, `mmol`). Cross-dimensional conversions such as `IU -> mg` raise `UnsupportedUnitConversionError`.
  - `strength_parser.py`: parses single-ingredient strengths and concentrations (`500 mg/5 mL -> 100 mg/mL`) while preserving raw values, units, and denominator structure in `product_ingredient_strengths`.
  - `product_comparator.py`: deterministic product differentiation (`exact_product_match`, `same_concept`, `same_ingredients_different_strength`, `same_ingredients_different_form`, `same_ingredients_different_route`, `different_release_characteristic`, `partial_composition_match`, `insufficient_information`, `conflicting_attributes`, `not_equivalent`), plus `product_attribute_evidence` conflict detection.

## Phase 4.7 — Alias & Synonym Intelligence

- **Traceable Alias Catalogue (`medication_aliases`, `medication_alias_evidence`, `medication_alias_suggestions`)**:
  - Every alias points via FK to exactly one canonical entity (`ingredient`, `concept`, `product`, `manufacturer`, or `dosage_form`).
  - **Verified vs. Suggested Separation**: fuzzy/phonetic suggestions are stored in `medication_alias_suggestions` (`pending`) and require clinician/reviewer approval (`approve_alias_suggestion`) before becoming `verified` in `medication_aliases`.
  - **Source & Licence Discipline**: DrugSetu remains live-only and is blocked from persistent alias storage.
  - **Normalizer & Resolver Integration**: `parse_medication_input()` preserves raw formulation tokens alongside normalized search keys; `MedicationResolver` consumes `ReferenceData.alias_index` and surfaces multi-target alias collisions as `ambiguity=True` with all candidate matches.
