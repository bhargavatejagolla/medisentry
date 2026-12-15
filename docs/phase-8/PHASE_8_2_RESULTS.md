# Phase 8.2 — CPU OCR Benchmark Results

## 1. Environment & Installed Versions
- **OS / Hardware:** `Windows-11-10.0.26300-SP0 AMD64`, `12` physical / `16` logical CPU cores, `15.65 GB` RAM.
- **Python:** `3.12.4` (`backend\.venv`)
- **Installed OCR & PDF Packages:** `pymupdf 2.2`, `pytesseract 0.3.13`, `paddlepaddle 3.3.1`, `paddleocr 3.8.0` (`PP-OCRv4` CPU with `enable_mkldnn=False` to avoid `paddlepaddle 3.3.1` oneDNN PIR bug on Windows).
- **System Binaries:** `tesseract.exe` is **not installed** on this Windows host.

## 2. Benchmark Dataset & Splits
- **Dataset:** `synthetic-rx-v1.0` (`backend/tests/fixtures/phase8_ocr/manifest.json`), `30` synthetic non-PHI documents across 5 categories (`clean_printed`, `scanned_noisy`, `rotated_photo`, `poor_quality`, `multipage_pdf`), split evenly into `development` (`10`), `validation` (`10`), and `test` (`10`) with zero `source_group_id` leakage.

## 3. Measured Results (`validation` split, 10 documents / 12 pages)

### 3.1 Engine Comparison (`basic` profile)
| Metric | PaddleOCR (`3.8.0` / `PP-OCRv4`) | Tesseract (`pytesseract 0.3.13`) |
|---|---|---|
| `available` | `True` | `False` (`ENGINE_NOT_INSTALLED`) |
| `mean_cer` | `0.1446` | `N/A` |
| `mean_wer` | `0.3059` | `N/A` |
| `medication_name_accuracy` | `1.0000` | `N/A` |
| `strength_accuracy` | `1.0000` | `N/A` |
| `avg_page_latency_ms` | `5155.75 ms` | `N/A` |
| `p95_page_latency_ms` | `8533 ms` | `N/A` |
| `peak_rss_mb` | `851.36 MB` | `N/A` |
| `failure_count` | `0` | `N/A` |
| `abstention_count` | `2` (`requires_review` on `poor_quality`) | `N/A` |

### 3.2 Preprocessing Profile Comparison (PaddleOCR)
| Profile | `mean_cer` | `mean_wer` | `med_acc` | `str_acc` | `avg_page_ms` | `peak_rss_mb` |
|---|---|---|---|---|---|---|
| `original` | `0.1446` | `0.3059` | `1.0` | `1.0` | `4810.42` | `822.05` |
| `basic` | `0.1446` | `0.3059` | `1.0` | `1.0` | `5155.75` | `851.36` |
| `enhanced` | `0.1471` | `0.3147` | `1.0` | `1.0` | `5237.33` | `867.61` |
| `document_scan` | `0.1303` | `0.3765` | `1.0` | `1.0` | `5384.17` | `884.59` |

### 3.3 Category Breakdown (`basic` profile, PaddleOCR)
- `clean_printed`: CER `0.0282`, WER `0.1471`, Med/Strength `1.0`, Avg Doc `3371 ms`
- `scanned_noisy`: CER `0.0408`, WER `0.2794`, Med/Strength `1.0`, Avg Doc `3446 ms`
- `rotated_photo`: CER `0.1820`, WER `0.2647`, Med/Strength `1.0`, Avg Doc `4352.5 ms`
- `poor_quality`: CER `0.0563`, WER `0.4265`, Med/Strength `1.0`, Avg Doc `3516.5 ms` (flagged `requires_review` for low quality)
- `multipage_pdf`: CER `0.4156`, WER `0.4118`, Med/Strength `1.0`, Avg Doc `16777 ms` (CER reflects repeated clinic header per PDF page vs single header in `reference_text`)

## 4. Recommendation & Limitations
- **Recommended Primary Engine for Phase 8.3:** `paddleocr` (`PP-OCRv4` CPU with `enable_mkldnn=False`) using `basic` profile for standard documents and `document_scan` for skewed photos. Peak RSS (`~851–885 MB`) fits comfortably within the 16 GB RAM budget under single-worker concurrency.
- **Limitations:** Synthetic corpus only (no real handwritten clinical prescriptions); `tesseract.exe` binary was not installed on this Windows host so Tesseract numbers could not be measured locally.
