# Phase 8.6 — Human Verification Workspace Architecture

- **Backend (`backend/app/prescriptions/review/`):** `schemas.py` and `service.py` manage field-level review (`pending | accepted | corrected | unreadable | missing | not_applicable | rejected`), candidate selection/rejection, medication-row decisions, and prescription-level verification without mutating `PatientMedicationRow` or raw OCR columns.
- **Frontend (`frontend/`):** Side-by-side `/patients/[id]/prescriptions/[jobId]/review` workspace (`PrescriptionReviewWorkspace`, `DocumentViewer`, `MedicationDraftCard`, `FieldReviewControl`, `CandidateComparison`, `ReconciliationFindings`, `VerificationFooter`, `ReviewHistory`) connected to FastAPI via Zod + TanStack Query.
