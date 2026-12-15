# Phase 8.4 — Resolver & Catalogue Audit

**Baseline:** Phase 8.3 (`aae6c49`) + Phase 4 Medication Resolver  
**Scope:** Static source audit of the existing Phase 4 resolver, confidence model, alias governance, attribute comparison, and Phase 8.1–8.3 prescription schema before writing Phase 8.4 integration code.

---

## 1. Existing Resolver Input/Output Behavior
- **Entrypoint:** `resolve_medication_against_catalogue(db: Session, req: ResolverInput) -> AdvancedResolutionResult` (`backend/app/medications/resolver/service.py`).
- **Input (`contracts.py`):** `ResolverInput(raw_text, catalogue_version_id=None, max_candidates=5, include_unverified_aliases=False)`.
- **Output (`contracts.py`):** `AdvancedResolutionResult` containing `raw_input`, `normalized_name`, `parsed_strength`, `parsed_dosage_form`, `parsed_release`, `catalogue_version_id`, `outcome` (`confirmed_automatically | candidate | ambiguous | unmatched | rejected`), `requires_clinician_review`, `selected_candidate`, `candidates`, and `explanation`.
- **Tokenization (`engine/normalizer.py`):** `parse_medication_input` extracts `normalized_name`, `strength_text`, `dosage_form_tokens`, `route_tokens`, and `release_tokens` from a single `raw_text` string.

## 2. Candidate Retrieval & Ranking
- Retrieves candidates across 4 layers:
  1. Verified aliases via `search_aliases(db, req.raw_text, catalogue_version_id=version_id, include_unverified=req.include_unverified_aliases)` (`backend/app/medications/aliases/service.py`).
  2. `MedicationProductRow` (exact normalized name, RapidFuzz `fuzz.ratio >= 78`, Jellyfish phonetic).
  3. `MedicationConceptRow` (exact / `fuzz.ratio >= 78`).
  4. `MedicationIngredientRow` (exact / `fuzz.ratio >= 78`).
- Preliminary ranking score: `0.45 * text_similarity + 0.25 * strength_score + 0.15 * formulation_score + 0.15 * exact_bonus`, sorted deterministically by `(-score, canonical_name, target_id)`.

## 3. Alias Verification & Rejection Behavior
- `include_unverified_aliases` defaults to `False`, excluding `provisional` and `suggested` aliases.
- Explicitly queries `MedicationAliasRow.verification_status == "rejected"`; if no valid candidates exist and a rejected alias matched, returns `outcome="rejected"`.

## 4. Strength, Ingredient, Form, Route & Release Limitations
- **No independent ingredient-composition input:** `ResolverInput` only accepts `raw_text`, not a structured ingredient list from OCR. Candidate `ingredients` returned by the resolver are **catalogue attributes**, not independently verified OCR composition.
- **Formulation & Route Comparison (`_compare_formulation`):** Returns `"unspecified"` when either input or product lacks `dosage_form`, `route`, or `release_characteristic`, and `"mismatch"` (`score=0.15`) when both are specified and disagree.
- **Attribute Comparison (`product_comparator.py`):** `compare_products` returns `insufficient_information` when active ingredients or strengths are missing, preventing silent interchangeability claims.

## 5. Automatic Confirmation Behavior (`confidence.py`)
- `classify_resolution_outcome` returns `"confirmed_automatically"` when `top_method in {"exact_product", "exact_concept", "exact_ingredient", "verified_alias"}`, `calibrated_confidence >= 0.88`, `not has_contradictions`, and neither strength nor formulation is `"mismatch"`.
- **Mandatory Phase 8.4 Safety Boundary:** For prescription drafts, `confirmed_automatically` **must NOT** be propagated as clinician confirmation. It must be downgraded to `prescription_resolution_status = "candidate"`, keeping `review_status = "pending"`, `final_*` columns `None`, and `resolved_concept_id` / `resolved_product_id` `None` until clinician verification.

## 6. Catalogue Versioning
- `_resolve_active_version_id` fails closed if no active published `MedicationCatalogueVersionRow` exists, returning `outcome="unmatched"` and `catalogue_version_id=None`. Every resolution snapshot must persist `catalogue_version_id`.

## 7. Existing Database Fields & Migration Decision
- `PrescriptionMedicationDraftRow` (`backend/app/db/models/prescription.py`) already contains:
  - `resolution_outcome`, `resolution_confidence`, `catalogue_version_id`, `resolved_concept_id`, `resolved_product_id`, `candidates_json`, `review_status`, and `final_*` fields.
- **Decision: Zero new migrations required.**
  - `candidates_json` will store a validated Pydantic `PrescriptionResolutionSnapshot` (`schema_version="8.4.0"`) preserving `resolver_outcome` separately from `prescription_resolution_status`, ranked candidates with independent comparison dimensions, missing attributes, and review reasons.
  - `resolved_concept_id` and `resolved_product_id` remain `None` until an authorized clinician confirms an identity in Phase 8.5/8.6.

## 8. Worker & Concurrency Architecture
- `monitoring_worker.py` uses dedicated-connection PostgreSQL advisory locks (`pg_try_advisory_lock`) and sanitized error classification.
- For `PrescriptionProcessingJobRow`, Phase 8.4 will implement atomic job claiming (`status == 'queued'` compare-and-set + `FOR UPDATE SKIP LOCKED` on PostgreSQL), bounded `attempt_count`, idempotent draft resolution (updating existing draft resolution columns in place without duplicating rows), and sanitized error states—never creating or modifying `PatientMedicationRow`.
