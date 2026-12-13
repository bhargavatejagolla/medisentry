# MediSentry — Medication Implementation Contracts

These contracts govern later Phase 4 subphases. They are design requirements, not implemented API claims.

## 1. Catalogue release contract

- Lifecycle: `draft -> validated -> published -> retired` (no direct publish from draft).
- A published release is immutable. Corrections create a new release.
- Record source, source release, retrieval/import time, checksum, licence, adapter version, row counts, validation report and approval actor.
- Idempotency key: source namespace + source release/checksum + adapter/schema version.
- A source may have one active published release at a time, but the composed catalogue may use multiple source releases. Define a catalogue manifest that pins all constituent releases.
- Never publish if required licence/access approval is absent or validation blockers remain.

## 2. Ingredient contract

- Stable internal UUID independent of source codes.
- Preferred name and normalized search name are separate from source labels.
- Synonyms and salt/active-moiety relationships require provenance and explicit relationship type.
- No inferred ingredient equivalence from string similarity alone.
- Drug class, renal adjustment and pregnancy safety facts do not belong as unqualified intrinsic ingredient attributes.

## 3. Concept contract

- Represents clinically meaningful composition/formulation, not a brand or package.
- Must contain at least one active ingredient before publication.
- Combination concepts preserve each active ingredient and its own strength.
- Strength has explicit numerator, unit, denominator, denominator unit and basis where applicable; preserve raw source strength.
- Dosage form, route and release characteristic are coded against a named code system/version or explicitly marked unknown/unmapped.
- Missing information remains missing; do not infer form/route/strength from brand string without verified source evidence.
- Stable key is deterministic and assigned only after equivalence review. It is not an external code.

## 4. Product and package contract

- Product links to one concept only when ingredients, strength, form, route and release evidence support equivalence.
- Product identity includes market/country and source identifiers where available.
- Brand/product names are not ingredients.
- Manufacturer retains raw source label plus a reviewed manufacturer identity.
- Package quantity and packaging label are separate from product identity.
- Historical price/discontinued values from datasets must carry their as-of date and must never be presented as current without fresh validation.

## 5. Terminology identifier contract

- Each identifier has a named code system, code, target entity, source, source release and effective/version context.
- Exactly one FK-backed target is required.
- No code is invented or inferred from a name.
- Enforce uniqueness with explicit null/version semantics; test on PostgreSQL and SQLite.
- Retired identifiers remain historically queryable and are not silently reassigned.

## 6. Provenance and conflict contract

- Preserve source record ID, source URI/reference, retrieval timestamp, source release, checksum, licence, raw payload/value and normalized assertion.
- Conflicting assertions remain visible with source and validation status.
- Define precedence by field and source authority; never apply a single global provider-precedence rule to all fields.
- Manual curation is an attributed assertion, not an invisible overwrite.
- Every import produces deterministic accepted/rejected/duplicate/conflict counts and a reviewable report.

## 7. Resolver contract

- Preserve raw user-entered medication name.
- Return candidates separately for product, concept and ingredient identity.
- Provide evidence per candidate: matched field, source, source release, exact/fuzzy/alias/identifier match, strength/form/route compatibility, missing fields and conflicts.
- Fuzzy/phonetic/embedding matches generate candidates only. They cannot independently confirm identity.
- Heuristic score is not a probability. Probability is displayed only after representative labelled calibration.
- Ambiguous or unresolved input remains unresolved; no forced best-match fallback.
- Resolver does not execute clinical safety rules.

## 8. Patient workflow contract

- Patient medication statement retains original name, source, dates, instructions, status, verification and audit history.
- Catalogue link is nullable until explicit clinician confirmation or a rigorously approved exact-identifier policy.
- Catalogue import/release changes never rewrite patient statements or prior confirmations.
- Reconciliation completion must preserve incompleteness acknowledgement and unresolved limitations.

## 9. Assessment contract

- Persist exact catalogue manifest/release IDs and safety-rule release IDs.
- Persist resolved concept/product identity, candidate evidence, resolver version and clinician confirmation status.
- Historical assessment output remains reproducible after catalogue updates.
- Absence of detected alert does not imply list completeness or safety.

## 10. API contract principles

Future catalogue APIs should be read-only for search and detail, authenticated/authorized according to organization policy, paginated, bounded, deterministic and version-aware. Identity confirmation must be a separate audited clinician action. Search endpoints must not mutate catalogue records or patient medications.

Suggested future endpoints (names provisional):
- `GET /catalogue/medications/search?q=...`
- `GET /catalogue/concepts/{concept_id}`
- `GET /catalogue/products/{product_id}`
- `POST /catalogue/resolve` (candidate generation only)
- `POST /patients/{patient_id}/medications/{medication_id}/identity-review` (audited clinician confirmation/rejection)

## 11. Security and operations contract

- DrugSetu/openFDA private keys are backend secrets only; never frontend, repository, logs or client-visible errors.
- Rotate keys that have been exposed in chat or repository history.
- External APIs are never required for interactive medication search after a release has been ingested, unless a deliberate live lookup workflow is designed.
- Apply timeout, retry, rate limit, circuit breaker and provider-specific error handling.
- Keep raw source data only as permitted by provider licence/contract.
