# Phase 8.2 — OCR Subsystem Architecture

## 1. Separation & Safety Boundaries
- **Immutable Originals:** `PatientDocumentRow` and Supabase Storage objects are never modified by preprocessing or OCR.
- **Derived Temporary Pages:** `preprocess_document_bytes` (`backend/app/prescriptions/ocr/preprocessing.py`) writes derived PNGs into an isolated `tempfile.mkdtemp(prefix="medisentry_ocr_")` directory using generated filenames (never uploaded filenames) and deletes them via context manager exit.
- **No Clinical or DB Coupling:** OCR providers (`PaddleOCRProvider`, `TesseractOCRProvider`) implement the `OCRProvider` protocol (`contracts.py`) and have zero database or medication-record access.
- **No Fabricated Confidence:** Missing or `-1` confidence values remain `None`. Image `PageQualityReport` metrics (`blur_score`, `contrast_score`, `quality_status`) are kept strictly separate from OCR confidence and clinical verification.

## 2. Package Layout
- `backend/app/prescriptions/ocr/quality.py` — `PageQualityReport`, `assess_page_quality`, `estimate_skew_angle`
- `backend/app/prescriptions/ocr/preprocessing.py` — PDF inspection/selective rendering (`fitz`), EXIF orientation, 4 profiles (`original`, `basic`, `enhanced`, `document_scan`), pixel/page caps
- `backend/app/prescriptions/ocr/contracts.py` — `OCRDocumentResult`, `OCRPageResult`, `OCRTextBlock`, `OCRProviderError`, `OCRErrorCode`
- `backend/app/prescriptions/ocr/registry.py` — `get_ocr_provider`, `list_registered_providers`
- `backend/app/prescriptions/ocr/providers/paddle.py` — `PaddleOCRProvider` (CPU-only, worker-cached model, page timeout)
- `backend/app/prescriptions/ocr/providers/tesseract.py` — `TesseractOCRProvider` (binary/lang check, explicit `--oem`/`--psm`, line grouping)
- `backend/app/prescriptions/ocr/benchmark/` — `dataset.py`, `metrics.py`, `runner.py`, `corpus_builder.py`, `reporting.py`
