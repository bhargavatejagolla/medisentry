# MediSentry — Unified Medication Intelligence Layer & API

## Architecture

MediSentry combines both local Indian datasets through one PostgreSQL-backed Medication Intelligence API without scanning CSV files during clinician searches:

1. **A–Z Medicine Dataset of India (`dataset/A_Z_medicines_dataset_of_India.csv`, 253,973 rows)**: primary product, brand, manufacturer, and salt composition foundation ingested via `AZIndiaCSVAdapter` -> staging -> draft catalogue.
2. **248K Supplementary Dataset (`dataset/medicine_dataset.csv`, 248,218 rows)**: supplementary uses, side-effect descriptions, therapeutic/chemical/action classes, habit-forming flag, and unverified substitute-name candidates ingested via `Medicine248KCSVAdapter` -> `medication_supplementary_profiles`.
3. **PostgreSQL Search Indexes (`0014_supp_248k_search`)**: `pg_trgm` GIN indexes on `medication_products.normalized_product_name`, `medication_ingredients.normalized_name`, `medication_aliases.normalized_alias`, and `medication_supplementary_profiles.normalized_name`.
4. **Live External Enrichment**: `DrugSetuLiveAdapter` serves strictly as an optional ephemeral fallback (`include_live_lookup=true`) and is never persisted as catalogue truth; `OpenFDAAdapter` and `DailyMedAdapter` enrich draft catalogues via staging.

## API Endpoints (`/medications/*`)

- `GET /medications/search`: Two-stage indexed search across canonical products, verified aliases, and 248K supplementary profiles (with optional ephemeral DrugSetu fallback).
- `GET /medications/{product_id}`: Canonical product attributes, dosage form, route, release mechanism, completeness, and verified/provisional aliases.
- `GET /medications/{product_id}/ingredients`: Structured composition and ingredient-specific strengths/concentrations.
- `GET /medications/{product_id}/candidates`: Unverified 248K substitute-name candidates (explicitly flagged `clinically_approved_substitution=false`).
- `GET /medications/{product_id}/classifications`: 248K therapeutic/chemical/action classes, uses, and side effects with disclaimers.
- `POST /medications/resolve`: Parses raw medication text (`parse_medication_input`), runs `MedicationResolver`, and queries verified catalogue aliases.
- `POST /medications/compare`: Deterministic product differentiation via `compare_products`.

## Chunked Ingestion CLI

```powershell
backend\.venv\Scripts\python.exe backend\scripts\ingest_datasets.py --source az --csv-path dataset\A_Z_medicines_dataset_of_India.csv --limit 5000 --version-tag az-india-draft-v1
backend\.venv\Scripts\python.exe backend\scripts\ingest_datasets.py --source 248k --csv-path dataset\medicine_dataset.csv --limit 5000
```
