# MediSentry — Phase 4.0–4.1 Medication Intelligence Architecture

**Baseline repository:** `942089b28ee9561a04d5d610d2e16ab095dd3891`  
**Scope:** Phase 4.0 audit and architecture freeze; Phase 4.1 canonical catalogue foundation  
**Status:** Architecture and additive schema foundation implemented; external data ingestion and resolver migration are intentionally later subphases.

## 1. Executive decisions

1. The canonical catalogue is the authoritative identity layer. Patient medication statements remain patient-owned clinical records and are never overwritten by catalogue imports.
2. Ingredient, clinical medication concept, branded product, manufacturer and external terminology identifier are distinct entities.
3. A medication concept is versioned within a catalogue release and also receives a stable key that can link equivalent concepts across releases. A stable key is an internal identity, not a substitute for an external terminology code.
4. External identifiers are version-aware and FK-bound to exactly one catalogue entity. We avoid a polymorphic `entity_type + entity_id` reference because it cannot enforce referential integrity.
5. The current CSV-based `ReferenceData` remains the legacy assessment/rule adapter during migration. Phase 4.1 does not silently switch the safety engine to an unvalidated new source.
6. Resolver output is a candidate identity decision, not a clinical safety conclusion. Clinical safety rules remain a separate Phase 5 concern.
7. AI is not the source of truth for medication identity. Deterministic parsing, canonical identifiers, curated aliases and explainable lexical ranking form the core. ML may later rank candidates using labelled data; it cannot fabricate a medicine or independently confirm a low-evidence match.
8. External data is imported through controlled, reproducible snapshots. Live API calls must not be required for routine clinical resolution.

## 2. Existing repository audit

### 2.1 Database / ORM

Existing models in `backend/app/db/models/medication.py`:

| Existing model | Existing purpose | Audit finding |
|---|---|---|
| `MedicationCatalogueVersionRow` | Version tag, source name, active flag | Too little provenance to reproduce a source release or verify an imported file. |
| `MedicationIngredientRow` | Canonical ingredient and a single optional terminology code | One code column cannot represent crosswalks or multiple terminology sources. |
| `MedicationConceptRow` | Concept name, optional strength text, dosage form, route, catalogue version | No stable cross-release key; strength is untyped free text; route/form lack codes; release characteristic is absent. |
| `MedicationConceptIngredientRow` | Concept-to-ingredient many-to-many relationship and amount text | Supports combination products, but amount is free text and ordering/role are not explicit. |
| `MedicationProductRow` | Product name, manufacturer text, brand flag, concept FK | No normalized product name, manufacturer entity, source release membership or product status. |
| `PatientMedicationRow` | Patient statement, optional `concept_id`, original name, dose details, resolution metadata | Correctly retains patient-specific provenance; `concept_id` is nullable and the legacy `resolved_med_id` is a string, not a catalogue FK. Preserve both during migration. |

The initial catalogue tables were created by `526cae5891a2_expand_clinical_orm_schema.py`. The migration chain continues through `0009_reconciliation_workflow`. Phase 4.1 adds revision `0010_medication_catalogue` after `0009`; it does not rewrite prior migrations.

### 2.2 Resolver, normalizer and reference adapter

- `backend/app/engine/resolver.py` contains the only medication name resolver found in the backend. It performs exact generic, exact brand, RapidFuzz `WRatio`, then a `jellyfish.metaphone` fallback.
- Resolver confidence is explicitly documented in code as a heuristic, not a probability. The current thresholds (`0.92` auto-accept and `0.75` ambiguous) are starting hypotheses, not clinically calibrated thresholds.
- Exact matches currently receive confidence `1.0` without a catalogue identifier, source provenance or candidate evidence beyond the matched string.
- Fuzzy search searches separate generic and brand indexes and collapses candidates by legacy `med_id`.
- Phonetic fallback examines only the first token and assigns a fixed confidence. This is insufficient for multiword/combination medicines and must be improved in 4.8–4.9.
- `backend/app/engine/normalizer.py` lowercases, removes punctuation, strips strength tokens and removes dosage-form/release tokens. That is useful for name lookup but loses clinically relevant distinctions such as modified release. Phase 4 must produce a structured parse alongside a search key, not discard formulation information.
- `backend/app/domain/reference.py` loads CSV files into in-memory dictionaries. Duplicate normalized names can overwrite earlier entries; there is no explicit conflict report, source manifest, database-backed catalogue read path or release checksum.
- `get_reference()` in `assessment_service.py` caches the CSV adapter. The assessment pipeline uses this adapter. The ORM catalogue is not yet the resolver's data source.

### 2.3 API and frontend

- `backend/app/api/medications.py` provides patient-scoped medication CRUD/history. It is not a global catalogue/search API.
- `backend/app/api/reconciliation.py` owns reported-list reconciliation and clinician decisions. It does not yet provide canonical product search and candidate evidence from the DB catalogue.
- `PatientMedicationManager` records free-text medication statements and displays their existing resolution metadata; it has no catalogue autocomplete or ingredient/formulation comparison.
- `PatientMedicationReconciliation` supports reported-name review and linking to existing patient medication rows; it does not yet search canonical concepts/products.
- `frontend/lib/schemas.ts` and the patient pages expose the legacy resolution fields. These contracts must remain backward compatible until the later integration subphases.

### 2.4 Current reference CSV inventory

The uploaded repository contains the following small starter reference files:

| File | Approximate records (excluding header) | Current role |
|---|---:|---|
| `medications.csv` | 15 | Legacy medicine IDs, generic name, drug class, brand list, renal flag and pregnancy category. |
| `interactions.csv` | 8 | Legacy pairwise interaction rules. |
| `renal_rules.csv` | 3 | Legacy renal rules. |
| `contraindication_rules.csv` | 4 | Legacy contraindication rules. |

These are starter/evaluator data, not a comprehensive medicine catalogue. Their `MED###` identifiers are not external terminology codes and must not be treated as RxCUI, SNOMED CT, NDC, CDSCO or ABDM identifiers.

#### CSV-to-catalogue mapping contract

| CSV field | Proposed treatment | Why / guardrail |
|---|---|---|
| `med_id` (`MED###`) | Preserve as a source-scoped legacy identifier (`MediSentry-HC04`) on the appropriate ingredient-level reference mapping; retain unchanged for evaluator compatibility. | It is not a globally stable clinical code and must not become the canonical UUID or an external standard code. |
| `generic_name` | Candidate canonical ingredient name after normalization and source review. | The starter row has no strength/form/route; do not fabricate a fully specified clinical drug concept from it. |
| `brands` | Store as candidate brand aliases for review in 4.7; promote to a product only after source-backed composition, manufacturer and product/formulation evidence are available. | A name-to-generic association alone is not enough to assert product equivalence. |
| `drug_class` | Preserve as a source-attributed classification string pending mapping to a licensed/authoritative class terminology. | Do not assume the free-text class is a normalized class code. |
| `renal_adjustment_flag`, `pregnancy_category` | Keep in the legacy evaluator reference adapter; do not migrate into ingredient facts or treat as current clinical guidance. | These are coarse flags, not patient-specific rules or authoritative prescribing information. Phase 5 will own validated safety rules and evidence. |
| `interactions.csv`, `renal_rules.csv`, `contraindication_rules.csv` | Keep in the separately versioned safety-rule reference domain, not the medication identity catalogue. | A rule is not a medication identity. Preserve rule IDs and provenance for Phase 5. |

No automatic bulk migration of these starter CSV rows into the published catalogue is performed in 4.1. The import pipeline in 4.3 will validate source authority, identity level and mappings before publication.

### 2.5 Key gaps and risks

| Gap | Why it matters | Planned resolution |
|---|---|---|
| CSV resolver and SQL catalogue are disconnected | Different parts of the product can identify the same medicine differently. | One catalogue-backed resolver in 4.8–4.12; legacy adapter retained until benchmark parity is demonstrated. |
| `resolved_med_id` is an untyped string | It cannot enforce a relationship to a canonical concept. | Preserve as legacy/evaluator key; use `concept_id` for canonical FK linkage. |
| Single terminology code on ingredient | Cannot represent mappings to ABDM, RxNorm, UNII, SNOMED CT, etc. | Versioned FK-backed `medication_identifiers`. |
| Free-text strength and dosage form | Cannot reliably distinguish concentrations, dosage forms or release types. | Typed strength/concentration/denominator and coded form/route fields. |
| Product/manufacturer data is shallow | Product-level disambiguation and market traceability are limited. | Manufacturer entity, product normalization, status and release membership. |
| Aliases not modeled | Brand synonyms and approved spellings cannot be curated independently. | Dedicated alias subphase 4.7. |
| No ingestion manifest/checksum | Imports cannot be reproduced or audited. | Catalogue version provenance now; controlled ingestion in 4.3–4.4. |
| No catalogue search API/UI | Clinicians cannot choose among canonical candidates. | 4.10–4.12. |

## 3. Canonical identity model

### 3.1 Entity definitions

- **Ingredient:** A normalized active substance or other explicitly classified ingredient. It is not a dose, dosage form, brand or finished medicine.
- **Medication concept:** A clinical medication identity representing an ingredient or a specific clinical drug composition, strength, dosage form, route and release characteristic. Combination concepts have multiple ingredient rows.
- **Product:** A marketed or branded product linked to a clinical concept. It can carry brand/product naming, manufacturer and market-specific identifiers. Two products can map to one clinical concept; the product is not the ingredient.
- **Manufacturer:** A normalized organization producing/labeling a product. Manufacturer text remains temporarily for compatibility, while `manufacturer_id` becomes the canonical link.
- **Identifier:** A code from an external terminology or registry, explicitly attached to one ingredient, concept or product, with its source release and catalogue version.
- **Catalogue version:** An immutable import/publish snapshot with source, release, checksum, licence and lifecycle state.
- **Patient medication statement:** A patient's reported, prescribed or administered medication event. It retains original text, source, dates, dose instructions, verification and audit history. It may link to a confirmed concept but is not itself a catalogue row.

### 3.2 Entity relationship diagram

```mermaid
erDiagram
    MEDICATION_CATALOGUE_VERSION ||--o{ MEDICATION_CONCEPT : snapshots
    MEDICATION_CATALOGUE_VERSION ||--o{ MEDICATION_PRODUCT : snapshots
    MEDICATION_CATALOGUE_VERSION ||--o{ MEDICATION_IDENTIFIER : publishes
    MEDICATION_CONCEPT ||--o{ MEDICATION_CONCEPT_INGREDIENT : contains
    MEDICATION_INGREDIENT ||--o{ MEDICATION_CONCEPT_INGREDIENT : participates
    MEDICATION_CONCEPT ||--o{ MEDICATION_PRODUCT : marketed_as
    MEDICATION_MANUFACTURER ||--o{ MEDICATION_PRODUCT : manufactures_or_labels
    MEDICATION_INGREDIENT ||--o{ MEDICATION_IDENTIFIER : identified_by
    MEDICATION_CONCEPT ||--o{ MEDICATION_IDENTIFIER : identified_by
    MEDICATION_PRODUCT ||--o{ MEDICATION_IDENTIFIER : identified_by
    MEDICATION_CONCEPT ||--o{ PATIENT_MEDICATION : confirmed_identity_for

    MEDICATION_CATALOGUE_VERSION {
      uuid id PK
      string version_tag UK
      string source_name
      string source_release
      string checksum_sha256
      string status
    }
    MEDICATION_INGREDIENT {
      uuid id PK
      string canonical_name UK
      string normalized_name
      boolean is_active
    }
    MEDICATION_CONCEPT {
      uuid id PK
      uuid catalogue_version_id FK
      string stable_key
      string concept_name
      decimal strength_value
      string strength_unit
      string dosage_form_code
      string route_code
      string release_characteristic
    }
    MEDICATION_CONCEPT_INGREDIENT {
      uuid concept_id FK
      uuid ingredient_id FK
      decimal amount_value
      string amount_unit
      string ingredient_role
    }
    MEDICATION_PRODUCT {
      uuid id PK
      uuid concept_id FK
      uuid catalogue_version_id FK
      uuid manufacturer_id FK
      string product_name
      string product_status
    }
    MEDICATION_MANUFACTURER {
      uuid id PK
      string name
      string normalized_name UK
    }
    MEDICATION_IDENTIFIER {
      uuid id PK
      uuid catalogue_version_id FK
      uuid ingredient_id FK
      uuid concept_id FK
      uuid product_id FK
      string terminology_system
      string terminology_code
    }
    PATIENT_MEDICATION {
      uuid id PK
      uuid concept_id FK
      string original_name
      string resolution_status
    }
```

The three target columns on `medication_identifiers` are nullable individually but a database check requires exactly one to be populated. This preserves real foreign-key integrity. Identifier uniqueness is scoped to terminology system, code and catalogue version so a code can legitimately recur across releases. A partial unique index permits only one active published version per source, while different source registries can each have their own active release.

### 3.3 Stable identity vs versioned snapshots

- `stable_key` is an internal, deterministic identity for a concept across catalogue releases. It must be assigned only after concept equivalence is established.
- `catalogue_version_id` identifies the exact snapshot row used by a resolution/assessment.
- External codes are stored separately in `medication_identifiers`, never overloaded into `stable_key`.
- A source's retired/obsolete concept must not be deleted if historical patient records or assessments reference it. Use lifecycle status and new snapshots.
- The catalogue import process must not mutate patient medication statements or historical assessment snapshots.

## 4. Strength, formulation and combination representation

The schema now supports typed numeric strength and concentration values, units, denominator values/units, coded dosage form and route, and release characteristic. The original `strength_text`, `dosage_form` and `route` fields remain for backward compatibility and display during migration.

Examples of why this matters:

- `500 mg tablet` and `500 mg/5 mL oral solution` are different products/concepts.
- Immediate-release and extended-release formulations are not silently collapsed.
- A fixed-dose combination must have one concept with multiple ordered ingredient rows and each ingredient's amount/unit; it must not be flattened into a single ambiguous ingredient string.
- A brand can map to a concept only when composition, strength, dosage form and release characteristics support that mapping.
- Missing strength or route remains missing/unknown; do not infer it from a brand name unless a verified product reference explicitly supports it.

## 5. External reference data strategy

The source hierarchy is deliberately layered. No single source covers Indian brands, global ingredients, product labels, regulatory status and images equally well.

| Source | Recommended use | Limits / controls | Decision |
|---|---|---|---|
| **ABDM Drug Registry** | Primary India-first registry candidate for branded medicines, generic clinical drugs and substances. The Government of India release reports 123,000+ branded drugs, 10,000+ generic drugs and 29,000+ substances, with search by generic, brand, substance and manufacturer. | Obtain the official API contract, sandbox/production access, permitted use, data refresh terms and redistribution/licensing terms before ingestion. Do not scrape the portal or assume an open bulk-download licence. | **Highest priority connector** after access approval and terms review. |
| **NLM RxNorm / RxNav / RxTerms / RxClass** | Global terminology normalization and crosswalks for ingredients, clinical drugs, branded drugs and classes; use RxCUI and source relationships as external identifiers. | RxNorm is US-market oriented and does not provide complete Indian market coverage. NLM notes most RxNorm API data is non-proprietary; some restricted source vocabularies require UMLS credentials. Follow NLM attribution and terms/rate limits. | **Core terminology crosswalk**, not the only Indian catalogue. |
| **DailyMed SPL API** | Structured label documents, label history, product/packaging metadata and available SPL media resources. | US labeling, not a complete India brand catalogue. Media is available only where supplied. Labels are product-specific and vary in completeness. | **Secondary label and media enrichment**. |
| **openFDA drug label / NDC** | Public structured label and NDC records; harmonized identifiers can help cross-reference RxNorm, UNII and product records. | Manufacturer-submitted content is not necessarily FDA-verified or identical to currently distributed products; FDA explicitly says not to use it alone for medical-care decisions. NDC listing is not proof of FDA approval. | **Supplementary source**, never an approval/safety oracle. |
| **CDSCO approved-drug search / Telangana DCA links** | Regulatory corroboration for India approvals, new drugs and local regulatory information. | Public search portal exists; a stable supported open API/data licence was not confirmed in this audit. | **Human/source verification path** until a supported API/data agreement is available. |
| **WHO INN / ATC-DDD** | Ingredient naming and drug-classification context. Useful for taxonomy and analytics, not product identity. | Complete ATC index files are available through a registered/purchased download; free web index and annual changes are available. WHO says ATC/DDD is not suitable by itself for therapeutic substitution or reimbursement decisions. | **Taxonomy enrichment only**; respect licence. |
| **Community datasets (e.g. Hugging Face)** | Candidate discovery or non-clinical exploratory comparisons after provenance review. | A dataset's claimed record count is not evidence of correctness, licensing, completeness, or clinical validity. Prices, reviews and interactions are not safe to ingest as authoritative facts. | **Do not seed production catalogue** without independent validation and licence review. |

### 5.1 API integration pattern

Implement source-specific adapters in Phase 4.3/4.10, not inside the resolver:

```text
ABDM / RxNorm / DailyMed / openFDA / approved local feeds
                         |
                  Source adapters
                         |
            Raw immutable source snapshots
                         |
          Schema + licence + checksum validation
                         |
             Mapping / crosswalk / deduplication
                         |
                Staging catalogue version
                         |
          Human review for ambiguous conflicts
                         |
              Validated / published snapshot
                         |
             Local DB-backed search and resolver
```

Operational requirements:
- Record source name, source release/date, retrieval time, source URL, licence, file checksum, adapter version and import report.
- Cache and snapshot source data. Clinical search must remain available when an external API is down.
- Apply rate limiting, exponential backoff, retry budgets and idempotent imports.
- Never overwrite a published catalogue version in place. Publish a new version and retain old versions for reproducibility.
- Keep raw source payloads or source locators only where terms permit; do not store restricted content unlawfully.
- Quarantine invalid records and identifier conflicts; never silently choose one.

### 5.2 Images and visual assets

Medication images are useful for product reference and clinician context, but are unsafe as the primary identity signal. A tablet image can be shared by multiple products, change by manufacturer/market, or be missing/incorrect.

- DailyMed exposes an SPL media endpoint (`/spls/{SETID}/media`) for media associated with a specific label. Use only where the source record explicitly links the media to the SPL/product.
- Keep image URL, source, SPL/product identifier, retrieval timestamp, licence/usage rights and checksum as media metadata in a later enrichment subphase.
- Do not use a general web image search to populate canonical medicine images.
- Do not infer a medication identity from a pill photograph or package image. Visual matching is not part of Phase 4's automatic resolver.
- Prefer a product/packaging image over loose-pill imagery, and label it as reference artwork, not proof of the dispensed medicine.

## 6. Algorithm and AI strategy

### 6.1 Resolver core

1. Parse raw input without discarding information: name tokens, strength, units, concentration, form, route, release terms and combination hints.
2. Normalize Unicode, whitespace, punctuation, unit aliases and known abbreviations with deterministic, tested rules.
3. Resolve exact external identifiers and verified aliases first.
4. Match canonical ingredient, clinical concept and product names separately.
5. Generate fuzzy candidates using RapidFuzz (e.g. WRatio plus token-aware scorers), then deduplicate by canonical concept/product identity.
6. Use phonetic matching only as a candidate-generation fallback; never let it automatically confirm a medicine.
7. Apply formulation/strength/route compatibility checks and rank candidates with explicit features.
8. Return ranked candidates, evidence, conflicts, missing attributes, source/version and a conservative resolution state.

### 6.2 Candidate ranking and ML

- Start with deterministic feature-based ranking and benchmark it on labelled examples.
- Features may include exact identifier match, verified alias match, token similarity, character similarity, ingredient overlap, strength compatibility, dosage-form compatibility, route compatibility, release compatibility, manufacturer/product evidence and top-two candidate margin.
- If sufficient labelled resolution data becomes available, evaluate a calibrated LightGBM/CatBoost ranking or classification model as a second-stage ranker. Validate on patient-/source-separated splits to prevent leakage.
- Report precision, recall, top-k recall, false-confirm rate, calibration error and subgroup performance by brand/generic, formulation and combination-product class.
- Embeddings can improve candidate recall for noisy text, but should not decide identity alone. Short medicine strings and near-spelling drug names make semantic similarity an unsafe confirmation criterion.
- LLMs may later explain already-grounded catalogue evidence in clinician-friendly language. They must not invent codes, ingredients, strengths, product equivalence or clinical safety decisions.

### 6.3 Confidence policy

The current resolver's numeric confidence is a heuristic. The new resolver must distinguish:
- lexical similarity score;
- evidence completeness;
- formulation/strength compatibility;
- candidate separation/margin;
- calibrated probability only if validated against a representative labelled dataset.

No probability label should be shown until calibration is demonstrated. Missing strength or formulation must remain visible. High similarity alone must never automatically confirm a medication.

## 7. Data boundaries and ownership

| Data | Owner | Mutable? | Rule |
|---|---|---|---|
| Canonical ingredients/concepts/products | Shared reference catalogue | New versions only after publish | Governed by source and release provenance. |
| Terminology identifiers | Shared reference catalogue | Versioned | One identifier row points to exactly one target entity. |
| Patient medication statement | Patient clinical record | Yes, through authorized audited workflow | Preserve original reported text and provenance. |
| Confirmed concept link | Patient clinical record | Clinician-reviewed | Link by `concept_id`; do not silently relink after catalogue updates. |
| Safety rule and interaction evidence | Phase 5 safety reference | Independently versioned | Not inferred from catalogue names or AI. |
| Assessment snapshot | Assessment history | Immutable historical record | Capture exact catalogue/rule versions and resolved identity evidence used. |

## 8. Backward compatibility and migration strategy

- Revision `0010_medication_catalogue` is additive and follows `0009_reconciliation_workflow`.
- Existing `strength_text`, `dosage_form`, `route`, ingredient terminology columns, product `manufacturer` text, `PatientMedicationRow.resolved_med_id` and nullable `concept_id` are retained.
- New typed fields are nullable where old data cannot be safely parsed. No unsafe automatic backfill is performed.
- Existing `med_id` values in evaluator CSV files remain external legacy keys within that adapter. They are not migrated into UUIDs or treated as terminology codes.
- New canonical concept links are populated only after a validated mapping and, where required, clinician confirmation.
- Existing assessments remain tied to their recorded `reference_version`; later work adds explicit catalogue version and concept identity snapshots without rewriting historical results.
- Migration downgrade removes only Phase 4.1 additions. Production downgrade must be treated as destructive to newly imported catalogue metadata and therefore requires a backup and explicit approval.

## 9. Phase 4.1 schema additions in this repository

Revision `0010_medication_catalogue` adds:

- Catalogue source release, source URL, licence, SHA-256 checksum, lifecycle status, import/publication timestamps and metadata JSON; only one active published version per source.
- Ingredient normalized name and active flag.
- Concept stable key, normalized name, typed strength/concentration/denominator values and units, coded dosage form/route, release characteristic, concept type and active flag.
- Concept-ingredient amount value/unit, order and ingredient role while preserving the existing `is_active_ingredient` compatibility flag with a consistency constraint.
- Manufacturer entity and normalized-name uniqueness.
- Product normalized name, manufacturer FK, catalogue version, packaging description and product status while preserving the legacy manufacturer text.
- Versioned `medication_identifiers` with FK-backed ingredient/concept/product targets, source release and exact-one-target constraint.

Not included yet: alias tables, source-specific API adapters, bulk ingestion, a catalogue search API, UI autocomplete, resolver replacement, product image ingestion or safety rules. These belong to their planned subphases.

## 10. Acceptance and remaining verification

Phase 4.0 audit and architecture are complete for the uploaded baseline. Phase 4.1 schema implementation is present in the working repository. Local checks run in this workspace:

- Python compileall: passed.
- `Base.metadata.create_all()` on SQLite: passed.
- Alembic head: `0010_medication_catalogue`.
- Migration upgrade/downgrade/re-upgrade and offline PostgreSQL SQL tests: included in `tests/migrations/test_alembic_migrations.py`.
- Focused migration + ORM + catalogue model tests: **9 passed**.
- Alembic drift check in SQLite migration test: passed (`No new upgrade operations detected`).

Not verified here:
- Full backend suite and resolver tests: this runtime lacks the declared `jellyfish` dependency.
- `mypy`: executable is not installed in this runtime.
- Frontend typecheck/build: Phase 4.1 does not change frontend code; not rerun in this environment.
- Live Supabase migration, RLS policy review and `alembic check`: not run. Do not apply revision `0010` to the live project until local verification is repeated in the user's configured environment and the migration SQL is reviewed.

### Next subphase boundaries

- **4.2:** terminology systems and mappings, including source-specific identifier policies.
- **4.3:** validated, idempotent source ingestion adapters (ABDM first subject to approved access; RxNorm next).
- **4.4:** publishing, immutable snapshots, checksums and rollback governance.
- **4.5–4.7:** brand/generic, formulation and alias normalization.
- **4.8–4.9:** catalogue-backed resolver and calibrated confidence.
- **4.10–4.12:** API, clinician UI and patient/reconciliation integration.

## 11. External references

- [ABDM Drug Registry announcement and portal/sandbox links](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2278991&lang=1&reg=3)
- [NLM RxNorm overview](https://www.nlm.nih.gov/research/umls/rxnorm/index.html)
- [NLM RxNorm API documentation](https://lhncbc.nlm.nih.gov/RxNav/APIs/RxNormAPIs.html)
- [NLM RxNav API sources, attribution and rate-limit guidance](https://lhncbc.nlm.nih.gov/RxNav/APIs/)
- [DailyMed REST web services, SPL history and media resources](https://dailymed.nlm.nih.gov/dailymed/app-support-web-services.cfm)
- [openFDA drug label data, update cadence and limitations](https://open.fda.gov/apis/drug/label/)
- [openFDA SPL data and licence information](https://open.fda.gov/data/spl/)
- [CDSCO approved-drug search](https://www.cdscoonline.gov.in/CDSCO/cdscoDrugs)
- [WHO ATC/DDD purpose and limitations](https://www.who.int/teams/health-product-and-policy-standards/inn/atc-ddd)
- [WHO Collaborating Centre ATC index access and annual updates](https://atcddd.fhi.no/atc_ddd_index_and_guidelines/atc_ddd_index/)
