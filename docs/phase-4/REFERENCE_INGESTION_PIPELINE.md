# MediSentry — Phase 4.3: Reference Data Ingestion Pipeline

## Overview

Phase 4.3 implements a staged, validation-first ingestion pipeline connecting MediSentry's external reference sources to draft catalogue versions without allowing unvalidated or external API data to overwrite published clinical records.

## Source Stack & Roles

| Source | Adapter | Role | Persistence Policy |
| --- | --- | --- | --- |
| A-Z Medicine Dataset of India CSV | `AZIndiaCSVAdapter` | Bulk Indian product & salt composition ingestion | Staged -> Draft `MedicationCatalogueVersionRow` (`CC BY-SA 4.0` attribution preserved) |
| openFDA (`/drug/ndc.json`, `/drug/label.json`) | `OpenFDAAdapter` | Targeted US regulatory enrichment (NDC, RxCUI, UNII) | Staged -> Draft catalogue (`non-validated` disclaimer preserved) |
| DailyMed v2 (`/spls.json`) | `DailyMedAdapter` | Structured SPL metadata & `setid` provenance | Staged -> Draft catalogue |
| DrugSetu (`/medicines/search`) | `DrugSetuLiveAdapter` | Live-only clinical lookup | **Never bulk-ingested or replicated into PostgreSQL** |

## Database Staging Layer (`0012_reference_ingestion`)

- `catalogue_import_batches`: tracks batch source, release, file/payload SHA-256 checksum, dry-run flag, validation/conflict/entity counts, and target draft version.
- `catalogue_staging_records`: holds raw payload, normalized payload, validation status (`pending`, `valid`, `rejected`, `conflict`), commit action (`pending`, `insert`, `update`, `skip`, `conflict`, `rejected`), and row-level errors/conflicts.

## Pipeline Lifecycle

1. **Stage & Validate (`stage_source_records`)**: parses and validates records, detects intra-batch duplicate `source_record_id` values, and writes staging rows without modifying catalogue tables.
2. **Preview / Dry-Run (`preview_import_batch`, `commit_import_batch(..., dry_run=True)`)**: compares staged records against the target draft catalogue version to classify `insert`, `update`, `skip`, and `conflict` rows with zero catalogue mutations.
3. **Controlled Commit (`commit_import_batch`)**: refuses non-`draft` catalogue versions; idempotently creates/updates manufacturers, ingredients, concepts, concept-ingredient links, products, and terminology mappings + evidence records.
