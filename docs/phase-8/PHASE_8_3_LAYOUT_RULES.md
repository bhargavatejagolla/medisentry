# Phase 8.3 — Layout & Field Parsing Rules

## 1. Layout & Reading Order (`layout.py`)
- **Line Grouping:** Groups OCR blocks into horizontal `PageLine`s via vertical overlap (`>= 0.45`) or baseline proximity (`<= 0.35 * ref_height`), sorting blocks left-to-right within each line.
- **Two-Column Detection:** Detects side-by-side columns when left/right block clusters span `>= 300px` with vertical overlap `> 40px`, ordering left column top-to-bottom before right column.
- **Region Classification:** Rule-based classification into `header`, `patient_info`, `prescriber_info`, `date_info`, `medications`, `instructions`, `table`, `footer`, `signature_stamp`, or `unknown` with explicit `reasons`.

## 2. Medication Row Association (`rows.py`)
- Medication starts require numbered list prefixes, dosage-form prefixes, medication-region membership, or non-instruction strength lines.
- Following instruction lines attach only within `<= 2.8 * line_height` vertical gap in the same column; if equidistant (`<= 10px` diff) to the next medication row, `association_ambiguous = True` and `competing_instruction_block_ids` are recorded.
- Orphan instructions at the top of page `N+1` are flagged `continuation_from_previous_page = True` and `association_ambiguous = True` rather than silently merged.

## 3. Clinical Field Distinctions (`fields.py`)
- **Strength vs Dose:** Standalone `ml` belongs to `dose` (`5 ml`), while `mg`/`mcg`/`g`/`iu`/`%` and `mg/5ml` belong to `strength`.
- **Ambiguous Dates:** Numeric `DD/MM/YYYY` where both parts `<= 12` and unequal are marked `uncertain` with `raw_text` preserved.
- **No Guessing:** Missing quantity is never calculated from dose × duration.
