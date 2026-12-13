# MediSentry — Phase 4 Migration and Backward-Compatibility Plan

## Current baseline

The supplied repository includes migration `0010_medication_catalogue_architecture.py` following `0009_reconciliation_workflow`. It is additive: new catalogue fields/tables are added while legacy patient medication fields and CSV resolver contracts remain.

## Required migration sequence

### Stage A — Validate existing migration
1. Confirm actual database Alembic revision and schema drift in a non-production copy.
2. Run clean upgrade, legacy-data upgrade, downgrade/re-upgrade and PostgreSQL SQL review.
3. Verify RLS/security policy behavior for all new shared catalogue tables; the supplied ZIP does not establish live Supabase policy verification.
4. Do not apply to production based only on SQLite tests.

### Stage B — Correct the model contract
1. Decide release membership semantics for concepts/products/identifiers.
2. Resolve nullable-version uniqueness behavior.
3. Define code-system and unit vocabularies.
4. Define ingredient-specific strength/concentration representation.
5. Define manufacturer jurisdiction identity and alias handling.
6. Define field-level provenance and source conflict storage.
7. Define concept type semantics and deprecate product-like concept types if not needed.

### Stage C — Add new structures additively
1. Add provenance/source-record staging structures.
2. Add alias and structured package models where required.
3. Add ingredient-specific strength components.
4. Add catalogue manifest pinning multiple source releases.
5. Add assessment resolution snapshots before switching resolver.
6. Keep all existing columns and response fields.

### Stage D — Backfill and dual-read
1. Backfill only values with deterministic, validated mappings.
2. Preserve raw text and source IDs for every migrated record.
3. Leave unknown/ambiguous values unlinked.
4. Compare old and new resolver candidates in shadow mode; do not change clinician-visible result yet.
5. Benchmark on labelled examples, including near-miss pairs and combinations.

### Stage E — Controlled cutover
1. Require acceptance thresholds for false-confirm rate, precision, recall@k, calibration and latency.
2. Roll out behind a feature flag to a test cohort.
3. Persist catalogue release and evidence in every assessment.
4. Monitor unresolved/ambiguous/conflict rates and clinician overrides.
5. Keep rollback to legacy adapter available until stability is demonstrated.

### Stage F — Deprecation
Only after all backend, frontend, dashboard, evaluator, report and integration consumers are migrated:
- stop writing legacy resolution fields;
- retain them read-only for the agreed compatibility window;
- export/retain historical mappings;
- remove legacy columns in a separate reviewed migration.

## Non-negotiable preservation rules

- Never rewrite `PatientMedicationRow.original_name` during catalogue import.
- Never auto-confirm weak fuzzy/phonetic matches.
- Never silently replace a previously clinician-confirmed concept when a new catalogue release appears.
- Never delete catalogue identities referenced by patient records or historical assessments; retire/archive instead.
- Never downgrade a production database containing imported catalogue data without backup and explicit approval.
