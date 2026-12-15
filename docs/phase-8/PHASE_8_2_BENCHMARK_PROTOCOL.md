# Phase 8.2 — CPU OCR Benchmark Protocol

## 1. Benchmark Corpus & Splits
- **Source:** Deterministic synthetic non-PHI prescription fixtures (`corpus_builder.py`) stored under `backend/tests/fixtures/phase8_ocr/` with SHA-256 verified `manifest.json`.
- **Categories:** `clean_printed`, `scanned_noisy`, `rotated_photo`, `poor_quality`, `multipage_pdf`.
- **Splits:** `development`, `validation`, `test` — enforced by `load_benchmark_dataset` to have zero `source_group_id` leakage across splits.
- **Ground Truth Rules:** Preserves `unreadable` / `missing` field states explicitly; unreadable fields must not be hallucinated.

## 2. Metrics & Error Severity
- **Text Metrics:** Character Error Rate (`CER = (S+D+I)/N`), Word Error Rate (`WER = (S+D+I)/N`).
- **Prescription-Specific Metrics:** Exact match on `medication_name`, `strength`, `dose`, `frequency`, `route`, `duration`, plus `unreadable_abstention_rate`.
- **Error Severity Classification:** Tracks `medication_name_substitution`, `strength_substitution`, `decimal_point_loss`, `unit_substitution`, `dose_error`, `frequency_error`, `route_error`, `duration_error`.
- **Resource & Latency Metrics:** Warm-up isolated from measured iterations; tracks `avg_page_latency_ms`, `p95_page_latency_ms`, `pages_per_minute`, `baseline_rss_mb`, and `peak_rss_mb` via `psutil`.

## 3. Reproducible CLI Execution
```bash
backend\.venv\Scripts\python.exe -m app.prescriptions.ocr.benchmark.runner `
  --dataset backend\tests\fixtures\phase8_ocr `
  --provider paddleocr `
  --profile basic `
  --split validation
```
