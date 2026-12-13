# MediSentry Phase 4.2 — Medication Terminology & Identity Standards

**Status:** Implemented (`0011_terminology_standards`)

## 1. Core Identity Principle

Every medication entity in MediSentry (`MedicationIngredientRow`, `MedicationConceptRow`, `MedicationProductRow`) has a **stable internal MediSentry UUID** independent of external data providers. External terminology codes are linked as versioned, evidence-backed mappings — never used as primary keys and never invented from medicine names.

## 2. Supported Terminology Systems

| Code | Name | Allowed Targets | Notes |
|---|---|---|---|
| `rxnorm` | RxNorm (NLM) | `ingredient`, `concept`, `product` | Stores real RxCUIs and `term_type` (`IN`, `SCD`, `SBD`, `GPCK`, `BPCK`) when provided by an authorized source (e.g. DailyMed). |
| `unii` | FDA UNII | `ingredient` | Unique Ingredient Identifier for active substances and moieties. |
| `ndc` | FDA National Drug Code | `product` | Marketed package/product code; never attached directly to an ingredient. |
| `dailymed_spl_setid` | DailyMed SPL Set ID | `concept`, `product` | Structured Product Labeling Set ID; identifies a label, not a single package. |
| `drugsetu_product_id` | DrugSetu Product ID | `product` | Indian marketed product identifier (subject to DrugSetu API terms). |
| `az_india_csv_id` | A-Z Indian Medicine Dataset ID | `product` | Original record ID from `A_Z_medicines_dataset_of_India.csv`. |
| `medisentry_internal` | MediSentry Internal Identity | `ingredient`, `concept`, `product` | Fallback internal reference when no external code exists. |

## 3. Mapping Lifecycle & Conflict Preservation

Supported `mapping_status` values:

- `verified` — confirmed from an authoritative source or clinician review.
- `provisional` — imported or matched pending verification.
- `conflicting` — a second distinct code was asserted for an entity that already holds a `verified` code in the same terminology system. Existing verified mappings are **never silently overwritten**.
- `rejected` — explicitly rejected by review.
- `unmapped` — entity has no external code yet (remains valid and usable via its internal UUID).
- `unsupported` — target/system combination is outside the system's semantic scope.

## 4. Combination Medication Rule

Combination products (e.g. Amoxicillin + Clavulanic Acid) map each active ingredient independently via `MedicationConceptIngredientRow` → `MedicationIngredientRow` → `MedicationIdentifierRow`, verified by `inspect_combination_ingredient_mappings()`. Combinations are never collapsed into a single fabricated ingredient code.

## 5. Security & RLS

Migration `0011_terminology_standards` enables and forces PostgreSQL Row Level Security with authenticated `SELECT` policies on `medication_manufacturers`, `medication_identifiers`, `terminology_systems`, and `medication_terminology_evidence`.
