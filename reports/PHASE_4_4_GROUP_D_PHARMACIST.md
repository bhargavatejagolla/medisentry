# Phase 4.4 Group D — Pharmacist Portal Integration Audit

**Scope**: `/pharmacy` (`frontend/app/pharmacy/page.tsx`), `/pharmacy/patients/[id]/prescriptions/[jobId]/review`, `/medications` + `pharmacy.py`, `prescriptions.py`, `reconciliation.py`, `catalogue.py`.

## Verified Capabilities

1. **Prescription Intake & Document Access**: `GET /pharmacy/prescription-queue` and `GET /patients/{id}/documents` (`document.read` restored in `0037`) surface persisted `PrescriptionProcessingJobRow` and `PatientDocumentRow` records created by patient or intake uploads.
2. **Medication Identity Resolution vs Clinical Verification**: `POST /medications/reviews` and `POST /medications/aliases/suggestions/{id}/{approve|reject}` enforce `medication.identity.resolve` / `prescription.review`. Confirming a catalogue match never automatically marks a `PatientMedicationRow` as clinically verified without explicit verification.
3. **Reconciliation & Re-Resolution**: `POST /patients/{id}/prescription-jobs/{job_id}/resolve` uses `require_any_permission("prescription.reconcile", "prescription.review")`, while `pharmacist` cannot mutate unrelated patient clinical conditions (`POST /patients/{id}/conditions` returns `403` after `patient.update` removal in `0037`).
4. **Pharmacist -> Clinician Escalation**: `POST /alerts/{alert_id}/escalations` persists `ClinicalEscalationRow` with `expected_alert_version` concurrency checks and shared state visibility across `/pharmacy` and `/clinical`.
