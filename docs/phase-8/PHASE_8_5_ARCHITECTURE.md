# Phase 8.5 — Prescription Intelligence & Reconciliation Architecture

- **Verification Gate (`comparator.py`):** Requires approved `PrescriptionVerificationRow`, `patient_identity_confirmed=True`, and clinician-confirmed draft (`review_status in ('confirmed', 'edited')`). Unverified drafts emit `awaiting_verification` findings rather than being silently excluded.
- **Deterministic Engines (`backend/app/prescriptions/reconciliation/`):**
  - `completeness.py` (missing, uncertain, unreadable fields)
  - `contradictions.py` (conflicting strengths/frequencies, ambiguous associations, cross-row conflicts)
  - `duplicates.py` (exact text, canonical identity, near-duplicate name similarity)
  - `comparator.py` (current vs historical/discontinued `PatientMedicationRow` comparison)
  - `service.py` (immutable `PrescriptionReconciliationAnalysisRow` persistence + `AuditEventRow`)
