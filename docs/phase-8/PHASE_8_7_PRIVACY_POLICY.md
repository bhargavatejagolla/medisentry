# Phase 8.7 — Privacy Policy

- `build_prescription_evidence_pack` excludes patient names, phone numbers, addresses, identifiers, raw prescription images, and raw OCR text.
- Tested explicitly in `test_demo5_evidence_grounded_groq_and_privacy` (`"SECRET_PATIENT_NAME_999" not in prompt`).
