# MediSentry Clinical Limitations & Boundaries (`CLINICAL_LIMITATIONS.md`)

1. **Decision Support Only:** MediSentry is a clinician-facing Medication Safety Second Pair of Eyes tool. It is **not** an autonomous prescribing, dispensing, or diagnostic authority.
2. **Human-in-the-Loop Verification:** OCR extractions, medication identity candidates, and reconciliation findings remain drafts until explicitly reviewed and verified by an authorized clinician. Neither OCR nor AI may mutate `patient_medications`.
3. **AI Explanation Scope:** Groq (`prescription_explainer.py`) only generates plain-language draft summaries over de-identified `PrescriptionEvidencePack` data. Clinical finding rationales are preserved deterministically, and any validation failure or provider outage falls back to `deterministic_fallback`.
4. **OCR & Layout Limits:** Measured on `prescription-validation-v1` (synthetic non-PHI data), PaddleOCR achieved `0.9474` row detection recall (`basic`), but two-column layouts missed 1 of 2 rows and handwritten/low-light scans require clinician verification against the source image. Tesseract was not benchmarked in this environment.
5. **External Reference Coverage:** openFDA and DailyMed cover US labels and cannot substitute for Indian clinical prescribing guidance.
