# Phase 8.3 — Structured Extraction Benchmark & Verification Results

## 1. Benchmark Scope & Dataset
- **Dataset:** `synthetic-rx-v1.0` (`backend/tests/fixtures/phase8_ocr`, `validation` split: `10` documents, `20` expected medication rows across `5` categories)
- **Pipeline:** `PaddleOCRProvider` (`basic` profile) → `extract_from_ocr_result` (`schema_version = "8.3.0"`)

## 2. Measured Extraction Metrics (`reports/phase8/extraction_benchmark.json`)
- **Row Detection:** `23` detected rows vs `20` expected rows (`7/10` documents exact row count).
- **Evidence Provenance:** `20/20` (`100%`) matched rows preserved `FieldEvidence` (page, block IDs, bounding boxes, rule ID).
- **Per-Field Match (`validation` split, `n = 20`):**
  - `medication_name`: `14/20` (`0.70`)
  - `strength`: `15/20` (`0.75`)
  - `dose`: `16/20` (`0.80`)
  - `frequency`: `16/20` (`0.80`)
  - `duration`: `14/20` (`0.70`)
  - `route`: `0/20` in strict substring check because `_ROUTE_MAP` normalizes `"PO"` -> `"Oral"` while ground truth stored `"PO"` (`raw_text` preserved `"PO"`).
- **Category Breakdown:**
  - `clean_printed` (`2` docs, `4` rows): `4/4` rows, `4/4` med_name, `4/4` strength
  - `poor_quality` (`2` docs, `4` rows): `4/4` rows, `4/4` med_name, `4/4` strength
  - `multipage_pdf` (`2` docs, `4` rows): `4/4` rows, `4/4` med_name, `4/4` strength
  - `scanned_noisy` (`2` docs, `4` rows): `5` detected rows, `2/4` med_name, `2/4` strength
  - `rotated_photo` (`2` docs, `4` rows): `6` detected rows, `0/4` med_name, `1/4` strength (under `basic` profile without deskewing; `document_scan` is recommended for rotated inputs).

## 3. Limitations & Next Work for Phase 8.4
- Synthetic corpus only (`10` validation documents); does not claim clinical accuracy on real handwritten prescriptions.
- Next (Phase 8.4): Connect `PrescriptionMedicationDraftRow` items to `backend/app/medications/resolver/service.py` (`ResolverInput`) to populate `resolution_outcome`, `resolution_confidence`, `resolved_concept_id`, `resolved_product_id`, and `candidates_json`, plus background job execution and clinician draft-edit/verification endpoints.
