# Phase 8.3 — Deterministic Structured Extraction Architecture

## 1. Pipeline Stages
`OCRDocumentResult` (Phase 8.2) → **8.3.1 OCR Normalization & Coordinate Mapping** (`normalization.py`) → **8.3.2 Layout Analysis & Reading Order** (`layout.py`) → **8.3.3 Medication Row Detection** (`rows.py`) → **8.3.4–8.3.7 Header, Field, Uncertainty & Provenance Extraction** (`fields.py`) → **8.3.8–8.3.9 Versioned Persistence & API** (`service.py`, `api/prescriptions.py`).

## 2. Schema Audit & Persistence Decisions
- Reused Phase 8.1 ORM models (`PrescriptionPageRow`, `PrescriptionExtractionRow`, `PrescriptionMedicationDraftRow`) with **zero new database migrations**.
- Raw OCR text (`PrescriptionExtractionRow.raw_text`), normalized layout/blocks (`layout_json`), structured header (`header_json`), and per-field provenance/uncertainty (`PrescriptionMedicationDraftRow.bbox_json`) are stored separately from clinician-edited `final_*` columns.
- Every re-run creates a new `extraction_version` without overwriting prior extraction history.
- Uncertain, unreadable, or conflicting fields remain `None` in scalar draft columns while preserving raw text and ambiguity reasons inside `bbox_json`.
