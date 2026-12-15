# Phase 8.3 — Structured Extraction Schema (`schema_version = "8.3.0"`)

## 1. Core Contracts (`backend/app/prescriptions/extraction/schemas.py`)
- **`NormalizedOCRBlock`:** `block_id`, `page_number`, `raw_text`, `normalized_text`, `bounding_box` (`original_page_pixels`), `processed_bounding_box`, `ocr_confidence` (nullable, never fabricated), `reading_order`, `source_engine`, `engine_version`, `model_version`, `preprocessing_profile`.
- **`ExtractedField`:** `field_name`, `raw_text`, `normalized_value`, `status` (`extracted | missing | uncertain | unreadable | conflicting | not_applicable`), `ocr_confidence`, `extraction_confidence`, `extraction_method`, `ambiguity_reasons`, `conflicting_candidates`, `evidence` (`list[FieldEvidence]`).
- **`FieldEvidence`:** `source_page`, `source_block_ids`, `raw_text`, `bounding_boxes`, `text_span`, `ocr_engine`, `ocr_version`, `preprocessing_profile`, `rule_id`, `rule_version`.
- **`MedicationRowDraft`:** `row_id`, `page_number`, `line_index`, `raw_line_text`, `source_block_ids`, `continuation_from_previous_page`, `association_ambiguous`, `competing_instruction_block_ids`, `fields` (`medication_name`, `generic_name`, `strength`, `dosage_form`, `dose`, `frequency`, `route`, `duration`, `quantity`, `instructions`), `ocr_confidence`, `extraction_confidence`, `bounding_boxes`.
