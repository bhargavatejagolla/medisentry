# MediSentry Phase 4 — Medication Intelligence Architecture

**Audit target:** `bhargavatejagolla-medisentry-9ca0d1a` repository ZIP supplied on 2026-12-13  
**Audit scope:** Phase 4.0 architecture audit and Phase 4.1 canonical catalogue foundation  
**Code changes:** None. This audit package contains documentation only.  
**Status:** Architecture review completed against the supplied snapshot; implementation acceptance remains conditional on the gaps and verification limits below.

## 1. Executive summary

The repository already contains meaningful Phase 4.1 groundwork: catalogue-version, ingredient, concept, concept-ingredient, product, manufacturer and terminology-identifier ORM models; migration `0010_medication_catalogue`; model tests; migration tests; and a Phase 4 architecture document.

The foundation is additive and preserves the existing patient medication workflow. The current evaluator resolver remains CSV-backed, which is appropriate during a staged migration. The supplied snapshot does **not** yet provide a catalogue-backed resolver, catalogue search API, clinician catalogue-selection UI, source ingestion pipeline, alias model, or assessment-level catalogue-version snapshot.

The existing Phase 4 document needs correction before it can be treated as the frozen design: its source strategy conflicts with the user's confirmed source decision, some schema limitations are understated, and its verification claims exceed what could be reproduced in this audit runtime.

### Architecture principle

**One canonical identity model; separately governed source representations; patient-owned medication statements; independently versioned clinical safety rules; complete provenance; no silent identity merge.**

## 2. Existing implementation audit

### 2.1 Database and ORM

Audited files:
- `backend/app/db/models/medication.py`
- `backend/app/db/models/patient.py`
- `backend/app/db/models/safety.py`
- `backend/app/db/models/__init__.py`
- `backend/migrations/versions/0008_medication_lifecycle_provenance.py`
- `backend/migrations/versions/0009_reconciliation_workflow.py`
- `backend/migrations/versions/0010_medication_catalogue_architecture.py`
- `backend/tests/unit/test_medication_catalogue_model.py`
- `backend/tests/migrations/test_alembic_migrations.py`

| Existing entity | Current implementation | Audit assessment |
|---|---|---|
| `MedicationCatalogueVersionRow` | Source name, version tag, source release/URL/licence/checksum, lifecycle status, timestamps, metadata JSON, active flag | Good starting release record. Metadata JSON needs a documented schema; source-level versioning alone does not yet prove a complete multi-source catalogue snapshot. |
| `MedicationIngredientRow` | Canonical/normalized name, active flag, legacy single terminology system/code, drug class and coarse renal/pregnancy flags | Ingredient identity exists, but legacy terminology/class/safety fields remain mixed into the identity table. Move/deprecate only after consumers are identified and compatibility is planned. |
| `MedicationConceptRow` | Optional catalogue version, stable key, normalized name, concept name, typed strength/concentration/denominator fields, form/route text and codes, release characteristic, concept type | Useful foundation, but nullable version, free-text units/codes, and overlapping concept types weaken the intended identity boundary. |
| `MedicationConceptIngredientRow` | Composite concept/ingredient PK, amount text/value/unit, order, role and legacy active flag | Supports combinations. A single amount value/unit is not sufficient for every concentration, salt-basis or complex fixed-dose representation. |
| `MedicationProductRow` | Concept FK, product name, legacy manufacturer text, manufacturer FK, optional version FK, packaging description, status, brand flag | Good separation from concept. Product package is currently a text field, not a structured package entity. Version/concept consistency is not enforced by a composite constraint. |
| `MedicationManufacturerRow` | Name, normalized name, country, one source name | Useful initial entity. Global normalized-name uniqueness may incorrectly merge same-name legal entities across jurisdictions; source attribution is too narrow for multi-source provenance. |
| `MedicationIdentifierRow` | Exactly one FK target among ingredient/concept/product; source/system/code/release/version | Strong design choice: real FKs avoid polymorphic references. Version is nullable, and uniqueness with nullable version may allow duplicate codes depending on DB semantics. Cross-version and source-target consistency need policy. |
| `PatientMedicationRow` | Patient-owned statement, original name, optional concept FK, dose details, provenance, lifecycle, verification and legacy resolver fields | Preserve as a patient record. Do not replace original text or silently relink concept when catalogue releases change. |
| Reconciliation session/items | Patient-reported list and clinician decisions | Keep separate from catalogue identity. Reconciliation currently links patient medication rows, not catalogue candidates. |

### 2.2 Resolver, normalizer and reference adapter

**Resolver:** `backend/app/engine/resolver.py`
- One resolver implementation is found in the backend.
- Uses exact generic, exact brand, RapidFuzz WRatio, then a Jellyfish metaphone fallback.
- Current numeric confidence is explicitly a heuristic, not a probability; thresholds are uncalibrated starting hypotheses.
- Exact matches return `1.0` despite the absence of canonical catalogue ID, source provenance and formulation evidence. This is a compatibility/evaluator score, not a clinically calibrated confidence.
- Fuzzy candidates collapse on legacy `med_id`; candidate evidence is limited.
- Phonetic fallback checks only the first token and can return a fixed `0.78`; it should only generate candidates, never confirm identity.
- No database catalogue, product identity, ingredient composition, source version or strength/form compatibility is used.

**Normalizer:** `backend/app/engine/normalizer.py`
- `normalize_name()` removes strength patterns and dosage-form/release tokens to create a lookup key.
- `extract_strength()` extracts only a narrow single strength token pattern.
- This is acceptable for legacy name lookup but loses formulation distinctions if used as the sole representation. It must not be repurposed as the canonical structured parser.
- A future parser should return both a lossless raw input and structured optional attributes (strength components, concentration, form, route, release, combination hints), plus a separate normalized search key.

**Reference adapter:** `backend/app/domain/reference.py`
- CSV files are loaded into in-memory dictionaries.
- Duplicate normalized generic/brand names can overwrite previous mappings during `build_indexes()` without a conflict report.
- `med_id` is a local evaluator identifier, not an external terminology code.
- Interaction, renal and contraindication CSVs are safety-rule inputs and must remain separate from medication identity catalogue records.

**Call sites:** `MedicationResolver` is used by `engine/pipeline.py` and `services/assessment_service.py`. The assessment service also writes legacy `resolved_med_id` and confidence into patient/assessment-related data. Do not remove this contract until a replacement has parity and explicit migration.

### 2.3 APIs and services

- `backend/app/api/medications.py` is patient-scoped CRUD, discontinuation and history. It is not a shared catalogue search API.
- `backend/app/api/reconciliation.py` owns reported-list intake and clinician reconciliation decisions. It does not yet return canonical catalogue candidates.
- `backend/app/services/assessment_service.py` loads the CSV `ReferenceData` and invokes the legacy resolver.
- `backend/app/engine/pipeline.py` uses the same CSV reference adapter for evaluator resolution and safety pipeline inputs.
- Dashboard services still inspect legacy resolution fields such as `resolved_med_id`.

There is no second independent medication name resolver found in the backend, but the architecture has two distinct identity stores: the CSV evaluator reference and the SQL catalogue. That is a source-of-truth split, not yet a duplicate resolver implementation.

### 2.4 Frontend

Audited patient workflow components:
- `frontend/components/patient-medication-manager.tsx`
- `frontend/components/patient-medication-reconciliation.tsx`
- `frontend/app/patients/[id]/page.tsx`
- `frontend/lib/api.ts`
- `frontend/lib/schemas.ts`

Current UI supports free-text medication statements, strength/dose/route/frequency, source, lifecycle, verification, history, bulk reported-list import and clinician reconciliation. It does not provide canonical product/concept autocomplete, ingredient composition evidence, ranked catalogue candidates, ambiguity evidence or catalogue version details. Keep current workflows functional while adding catalogue identity review as a separate capability.

### 2.5 Reference data inventory

The supplied repository contains starter reference files under `backend/data/reference/`:
- `medications.csv` — 15 data rows (legacy medication IDs, generic names, drug class, brand list, coarse flags).
- `interactions.csv` — 8 data rows.
- `renal_rules.csv` — 3 data rows.
- `contraindication_rules.csv` — 4 data rows.

These counts describe the supplied ZIP, not the full hackathon-provided hidden/evaluation resources.

#### Safe mapping contract

| Legacy field | Treatment |
|---|---|
| `med_id` (`MED###`) | Preserve as source-scoped legacy identifier under a MediSentry evaluator namespace. Never use as UUID or RxNorm/ABDM/SNOMED/NDC code. |
| `generic_name` | Ingredient candidate, subject to normalization and validation. Do not infer strength/form/route. |
| `brands` | Candidate alias/product names only. Promote to a marketed product only after product composition/formulation evidence is verified. |
| `drug_class` | Preserve as source-attributed raw classification until terminology/licence mapping is verified. |
| `renal_adjustment_flag`, `pregnancy_category` | Keep in the legacy evaluator adapter. They are coarse reference flags, not authoritative current clinical guidance or intrinsic ingredient facts. |
| interactions/renal/contraindication CSVs | Separate safety-rule domain with independent provenance/versioning. Never move into the identity catalogue. |

No automatic import of these rows into a published canonical catalogue should occur without the controlled staging, validation and approval process.

## 3. Canonical identity and boundaries

### 3.1 Identity levels

1. **Ingredient:** active substance identity, with verified naming and terminology mappings. Salt/active-moiety relationships must be explicit and source-backed; similar strings are not proof of equivalence.
2. **Medication concept:** clinically meaningful composition/formulation identity. A concept includes one or more active ingredients and their ingredient-specific amounts/strengths, with supported form, route and release characteristics.
3. **Marketed product:** a product marketed in a country/market under a brand or generic name, linked to a concept only when composition and formulation evidence support that link. Manufacturer and package are product metadata/relationships.
4. **Package/presentation:** a pack size or sale presentation for a product. Packaging does not change ingredient or clinical concept identity.

A brand is a product name/alias, not an ingredient. A product is not a clinical concept. A concept is not a patient prescription.

### 3.2 Domain ownership

| Domain | Owns | Must not own |
|---|---|---|
| Shared medication catalogue | Ingredients, concepts, products, packages, aliases, terminology identifiers, source provenance and catalogue releases | Patient dose instructions, patient status, clinical risk decisions |
| Patient medication record | Original reported text, prescribed/reported/administered status, dose instructions, dates, source, verification, clinician-confirmed concept/product link and audit history | Shared catalogue facts or automatic catalogue updates |
| Reconciliation | Reported list, source context, clinician decisions, unresolved items, completeness limitations | Automatic identity confirmation or safety conclusions |
| Safety reference/engine | DDI, contraindication, renal and other evidence-backed rules, rule versions and assessment outcomes | Guessing identities from names or treating catalogue absence as proof of safety |
| Assessment snapshot | Exact resolved identities/evidence, catalogue version, safety-rule version, input/context snapshot and output | Mutable current catalogue state |

A no-alert result must never be worded as proof that the medication list is complete or safe.

## 4. Proposed target ER design

The current schema is a useful additive base. The following is the target conceptual design; table names/cardinalities are subject to compatibility review before future migrations.

```mermaid
erDiagram
  CATALOGUE_RELEASE ||--o{ SOURCE_RECORD : captures
  SOURCE_RECORD ||--o{ SOURCE_FIELD_ASSERTION : asserts
  INGREDIENT ||--o{ CONCEPT_INGREDIENT : participates
  MEDICATION_CONCEPT ||--|{ CONCEPT_INGREDIENT : contains
  MEDICATION_CONCEPT ||--o{ MEDICATION_PRODUCT : marketed_as
  MANUFACTURER ||--o{ MEDICATION_PRODUCT : manufactures
  MEDICATION_PRODUCT ||--o{ PRODUCT_PACKAGE : has
  INGREDIENT ||--o{ MEDICATION_IDENTIFIER : identified_by
  MEDICATION_CONCEPT ||--o{ MEDICATION_IDENTIFIER : identified_by
  MEDICATION_PRODUCT ||--o{ MEDICATION_IDENTIFIER : identified_by
  MEDICATION_PRODUCT ||--o{ MEDICATION_ALIAS : named_by
  MEDICATION_CONCEPT ||--o{ MEDICATION_ALIAS : named_by
  PATIENT ||--o{ PATIENT_MEDICATION : records
  MEDICATION_CONCEPT o|--o{ PATIENT_MEDICATION : clinician_confirms
  ASSESSMENT ||--o{ ASSESSMENT_MEDICATION_SNAPSHOT : snapshots
  PATIENT_MEDICATION ||--o{ ASSESSMENT_MEDICATION_SNAPSHOT : assessed_as
  CATALOGUE_RELEASE ||--o{ ASSESSMENT_MEDICATION_SNAPSHOT : used_by
```

`SOURCE_RECORD` and `SOURCE_FIELD_ASSERTION` represent a recommended provenance layer for multi-source facts. It can be implemented with normalized tables or a rigorously versioned assertion model; do not treat free-form JSON alone as sufficient for high-value conflicting facts.

## 5. Phase 4.1 schema review and required design decisions

### Keep
- UUID-backed ingredient, concept and product entities.
- Many-to-many concept/ingredient relationship.
- Separate manufacturer entity.
- FK-backed external identifiers with exactly-one-target check.
- Catalogue lifecycle and checksum fields.
- Patient medication's nullable concept FK and preserved original name.
- Legacy text/IDs during staged compatibility period.

### Correct or explicitly constrain before declaring 4.1 production-ready
1. **Version membership:** `catalogue_version_id` is nullable on concepts, products and identifiers. Define whether every published entity must belong to a release; after safe backfill, published catalogue entities should require a release membership. Keep shared ingredient identity separate from source-specific release membership.
2. **Stable key semantics:** uniqueness is `(catalogue_version_id, stable_key)`, so the same key can occur in multiple releases, as intended. Define a canonical key algorithm and never use it as a substitute for an external terminology code. A null version weakens uniqueness.
3. **Identifier uniqueness:** SQL unique constraints generally permit multiple NULL values. If `catalogue_version_id` is nullable, duplicate system/code/target mappings may pass. Require a version or use a deliberate null-safe uniqueness strategy and test on PostgreSQL and SQLite.
4. **Concept types:** current values include `ingredient_only`, `clinical_drug`, `branded_drug`, `packaged_product`. The last two blur product and concept levels. Define semantics or deprecate them; marketed brand/package identity belongs in product/package entities.
5. **Strength model:** concept-level single strength fields are insufficient for all multi-ingredient combinations. Ingredient-specific strength needs explicit numerator/denominator/basis semantics. Define unit normalization and salt-vs-active-moiety basis before ingesting datasets.
6. **Dosage form/route:** code columns are plain strings, not FK-backed controlled vocabularies. Define code-system namespace, display, version and unknown/unspecified states. Never infer route from brand text.
7. **Packages:** `packaging_description` is free text. Add structured package presentation only if the actual product sources require it; preserve raw package label.
8. **Manufacturer identity:** global normalized-name uniqueness may conflate same-name entities across countries/legal entities. Define jurisdiction-aware identity and aliases; retain raw source manufacturer name.
9. **Provenance:** catalogue version metadata is not enough to retain conflicting field-level assertions from several providers. Preserve source record IDs, retrieval times, raw values, licence, source release, checksum and validation/approval decisions.
10. **Legacy fields:** `MedicationIngredientRow.terminology_system/code`, `drug_class`, `renal_adjustment_flag`, `pregnancy_category`, and `MedicationProductRow.manufacturer` overlap newer structures. Mark as legacy/deprecated and migrate only after read/write consumers are proven absent.
11. **Assessment reproducibility:** assessment snapshots currently need explicit catalogue release and concept/product resolution evidence. Add this before catalogue-backed resolver is used in clinical assessment.
12. **Patient link semantics:** patient medication concept link is nullable, but the current API does not expose a catalogue candidate review/confirmation workflow. Only clinician-reviewed confirmation should populate it.

## 6. Confirmed source strategy for MediSentry

This section reflects the user's confirmed selection, not a claim that access/licensing has already been verified.

| Source | Intended responsibility | Guardrails |
|---|---|---|
| DrugSetu | India-focused marketed products, brands, salts/compositions, manufacturers and product details | Verify actual authenticated API schema, rate limits, trial/paid terms, data licence, retention and bulk replication rights. Do not bulk copy or persist beyond permission. Private key backend-only. |
| openFDA | US regulatory enrichment: labels, NDC, recalls and adverse-event reports where useful | Treat as submitted/reformatted regulatory data with source limitations. Adverse-event reports do not establish causation; NDC listing is not proof of approval. Backend key only; rotate any key exposed in chat/repository. |
| DailyMed | Structured US SPL labels, label history, NDC/packaging links and source-backed label details | Preserve SETID, label version/history and timestamps. US labels are not a complete India catalogue. |
| A–Z Medicines Dataset of India (Kaggle) | Candidate local Indian product catalogue enrichment and resolver benchmark material | Actual CSV must be audited before ingestion. Dataset page reports CC BY-SA 4.0; review obligations. Historical price/discontinued values must not be presented as current. Not a clinically validated safety reference. |
| HC-04 curated medicine/interaction resources | Foundational evaluator and safety reference inputs | Preserve evaluator IDs and rule provenance; keep separate from catalogue identity. |

**Not in the confirmed source stack:** DrugBank is excluded. RxNorm is not currently selected. ABDM is not currently selected. Do not add either without a new explicit decision. A future terminology crosswalk can be evaluated separately if a concrete need and licence/access path are established.

### Source adapter contract

Each adapter must be isolated from resolver and clinical engine code. It must:
- authenticate using backend secrets only;
- enforce provider-specific timeout, retry, backoff and rate limits;
- store raw response/file checksum and retrieval timestamp where permitted;
- validate schema and source licence before staging;
- normalize into staging records without automatic canonical merges;
- preserve source record identifiers and raw field values;
- emit deterministic import reports and conflict queues;
- be idempotent for the same source release/checksum;
- support dry-run and reject/rollback before publication;
- never be called live for every clinician search.

## 7. Resolver contract (future 4.8–4.9)

Input: raw reported medication name plus optional strength, dose, route, form, release, manufacturer, market and source context. Preserve all original text.

Pipeline:
1. Parse losslessly into raw string plus structured optional attributes.
2. Normalize Unicode, whitespace, punctuation and approved unit/name aliases.
3. Match exact verified external identifiers and approved aliases.
4. Search ingredient, concept and product namespaces independently.
5. Generate fuzzy candidates (RapidFuzz) and phonetic candidates as recall aids only.
6. Rank with explicit evidence: name similarity, ingredient composition, strength/concentration, form, route, release, manufacturer, market and candidate margin.
7. Flag conflicts and missing attributes.
8. Return ranked candidates with source/version/evidence and conservative state: `unmatched`, `candidate`, `ambiguous`, `confirmed` only after explicit clinician action or an approved deterministic exact-identifier policy.

The resolver does not prescribe, diagnose or run clinical safety rules. No LLM/embedding output may independently confirm identity. A heuristic score must not be labelled probability. Phonetic match alone must never auto-confirm.

## 8. Backward compatibility and migration plan

1. Keep existing CSV evaluator `ReferenceData` and resolver behavior intact while catalogue work proceeds.
2. Keep `resolved_med_id`, `resolution_confidence`, `resolution_method`, `resolution_status`, `resolution_ambiguity`, `original_name`, and patient medication lifecycle/history fields until all API/UI/dashboard/assessment consumers are migrated.
3. Add catalogue identity as nullable and additive; do not bulk-populate patient `concept_id` from weak string matches.
4. Introduce dual-read/dual-write only with explicit mapping and telemetry; avoid two independent resolution decisions for the same request.
5. Add catalogue release and resolution evidence to immutable assessment snapshots before switching assessment resolution.
6. Build labelled benchmark parity between legacy evaluator and new catalogue resolver. Track false-confirm rate and top-k recall; no switch based only on average similarity.
7. Migrate patient concept links only through verified mapping or clinician review. Preserve unmatched and ambiguous states.
8. Deprecate legacy columns only after zero remaining consumers, data export, rollback window and a separate migration review.
9. For production, back up before migration; test upgrade, downgrade and re-upgrade on a copy; review generated PostgreSQL SQL; apply through controlled deployment. Never downgrade after live catalogue data exists without explicit backup/approval.

## 9. Audit verification performed on supplied ZIP

- ZIP inventory and relevant backend/frontend/docs/migration files inspected.
- `python -m compileall -q app migrations tests`: passed.
- `pytest -q tests/unit/test_medication_catalogue_model.py tests/migrations/test_alembic_migrations.py`: **6 passed**.
- Full backend test collection (excluding only the resolver test file) was attempted but collection was blocked because `jellyfish` is not installed in the audit runtime; several test modules import the resolver transitively.
- Frontend typecheck/build was not run because `frontend/node_modules` is absent in this audit runtime.
- Live Supabase migration/RLS verification was not run; no live credentials/database were available in the ZIP.
- The ZIP does not contain `.git`, so repository branch, working-tree cleanliness and the documented baseline commit cannot be independently verified from this artifact.

These are audit-runtime results, not claims about the user's local environment or CI.

## 10. Phase 4.0 exit decision

**Conditionally accepted as an architecture baseline, not production-ready catalogue implementation.**

Before Phase 4.1 is called complete, the team must resolve the 12 schema decisions in Section 5, reconcile the existing architecture document with the confirmed source strategy, and verify the migration against the actual PostgreSQL/Supabase schema. No new code should be written until the architecture and migration contracts are reviewed and approved.
