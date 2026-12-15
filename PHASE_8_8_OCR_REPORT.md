# Phase 8.8.1–8.8.2 — OCR & Extraction Evaluation Report (`PHASE_8_8_OCR_REPORT.md`)

**Dataset:** `prescription-validation-v1` (`backend/tests/fixtures/prescription-validation-v1/manifest.json`)  
**Engine:** `paddleocr` (PP-OCRv4 CPU)  
**Samples:** 12 synthetic non-PHI prescriptions across 12 clinical & image-quality categories (`clear_printed`, `low_resolution_phone`, `rotated_skewed`, `blurred_poor_light`, `multipage_pdf`, `two_column_table`, `handwritten_noisy`, `missing_fields`, `brand_generic_ambiguity`, `combination_medicines`, `similar_names_strengths_forms`, `conflicting_duplicate`).

---

## 1. Aggregate Benchmark Results (`eval_results.json`)

| Metric | `basic` Profile | `enhanced` Profile | Notes |
|---|---:|---:|---|
| Sample count | 12 | 12 | 0 runtime failures |
| Mean CER | 0.0764 | 0.0810 | Character Error Rate |
| Mean WER | 0.2796 | 0.3116 | Word Error Rate |
| Mean Latency (ms) | 15,797.0 | 13,988.3 | CPU inference |
| P95 Latency (ms) | 29,915.1 | 13,264.2 | CPU inference |
| Peak Process RSS (MB) | 810.4 | 810.4 | Measured via `psutil` |
| Row Detection Recall | 0.9474 | 0.9474 | 18/19 rows (2-col missed 1 row) |
| Medication Name Accuracy | 0.9444 | 0.9444 | 17/18 |
| Strength Accuracy | 0.8889 | 0.8333 | `basic` outperformed `enhanced` |
| Dose Accuracy | 0.9444 | 0.9444 | 17/18 |
| Frequency Accuracy | 0.9444 | 0.9444 | 17/18 |
| Route Accuracy | 0.9444 | 0.9444 | Normalized `PO` / `Oral` |
| Duration Accuracy | 0.9444 | 0.9444 | 17/18 |

---

## 2. Abstention & Known Limitations

- **Abstention Check (`missing_fields_001`):** Direct extraction verification on `"1. Tab Metformin - frequency unclear"` confirmed `strength` = `missing` (`None`), `dose` = `missing` (`None`), `frequency` = `unreadable` (`None`), and `duration` = `missing` (`None`). The initial `validation_v1.py` run reported `abstention_accuracy: 0.0` solely because the metric helper read `raw_text` (`"frequency unclear"`) instead of checking `status in ("missing", "unreadable")`; the metric helper was corrected in `validation_v1.py`.
- **Two-Column Layout (`two_column_table_001`):** Detected 1 of 2 rows (`detected_rows: 1`, `expected_rows: 2`), showing that side-by-side two-column layouts remain a known layout segmentation limitation.
- **Multipage PDF CER (`multipage_pdf_001`):** CER was `0.3976` due to multi-page header/line alignment differences.
- **Tesseract:** Not benchmarked in this environment (Tesseract executable not installed).
