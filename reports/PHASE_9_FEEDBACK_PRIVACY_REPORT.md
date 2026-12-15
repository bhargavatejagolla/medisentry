# Phase 9 Feedback Privacy & Data Quality Report

## Implemented Controls
- **Free-Text PII Scrubbing**: `scrub_free_text_pii()` in `backend/app/medications/feedback/service.py` redacts emails (`[REDACTED_EMAIL]`), `Patient`/`Name`/`Address` prefixes (`[REDACTED_PII]`), `MRN`/`UHID`/`DOB`/`ID` tokens (`[REDACTED_ID]`), ISO/slash dates (`[REDACTED_DATE]`), and phone numbers (`[REDACTED_PHONE]`) before governed dataset export.
- **Task-Specific Label Mapping**: `_label_for_task()` maps decisions per task rather than collapsing `ambiguous` or `corrected` to `0`:
  - `candidate_ranking`: `confirmed -> 1`, `rejected -> 0`, `ambiguous`/`corrected -> None` (excluded).
  - `ambiguity_abstention`: `ambiguous -> 1`, `confirmed`/`rejected -> 0`, `corrected -> None`.
  - `hard_negatives`: `rejected -> 0`.
  - `entity_extraction` / `abbreviation`: `confirmed -> 1`, `corrected` (with `corrected_identity`) `-> 1`.
- **Server-Derived Attribution & Append-Only Audit**: `POST /medications/intelligence/feedback`, `/approve`, and `/dispute` derive `reviewer_id = str(context.user_id)` and record immutable rows in `FeedbackApprovalAuditRow`.
- **Organization Isolation**: `FeedbackIntelligenceStore` scopes queries and approvals by `organization_id`.
