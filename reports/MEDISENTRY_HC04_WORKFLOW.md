# MediSentry — End-to-End HC-04 Hospital Workflow

## 1. Mapping HC-04 Problem Statement to MediSentry Components

| HC-04 Stage | Real Hospital Actor | MediSentry Route & UI | Backend API & Service | Persisted Tables |
| :--- | :--- | :--- | :--- | :--- |
| **1. Patient Registration** | Intake Staff / Clinician | `/patients` (`Create Patient`) | `POST /patients` → `assessment_service.create_patient` | `patients`, `patient_access`, `patient_identifiers`, `audit_events` |
| **2. Multi-Doctor Prescription Intake** | Intake Staff / Nurse | `/patients/[id]` (`PatientDocuments`) | `POST /patients/{id}/documents`, `POST /documents/{id}/prescription-jobs` | `patient_documents`, `prescription_processing_jobs` |
| **3. OCR & Extraction** | Background Worker (`worker_runner`) | `/patients/[id]/prescriptions/[jobId]/review` | `app.prescriptions.worker_runner` (PaddleOCR + layout/field extractor) | `prescription_extraction_runs`, `prescription_medication_drafts` |
| **4. Medication Identity Resolution** | Pharmacist / Automated Resolver | `/medications` & Prescription Review UI | `POST /prescription-jobs/{jobId}/resolve`, `POST /catalogue/resolve`, `POST /medications/intelligence/analyze` | `medication_products`, `medication_concepts`, `prescription_candidate_resolutions` |
| **5. Multi-Doctor Reconciliation** | Pharmacist / Clinician | `/patients/[id]` (`PatientMedicationReconciliation`) | `POST /reconciliation`, `POST /reconciliation/{id}/items/import`, `POST /reconciliation/{id}/complete` | `medication_reconciliation_sessions`, `medication_reconciliation_items`, `patient_medications` |
| **6. Deterministic Safety Assessment** | Clinician | `/patients/[id]` → `/assessments/[id]` | `POST /patients/{id}/assessments` → `run_and_persist_assessment` | `assessments`, `assessment_medication_snapshots`, `alerts` |
| **7. Clinical Review & Attestation** | Clinician / Pharmacist | `/workqueue` → `/alerts/[id]` | `GET /alerts/workqueue`, `POST /alerts/{id}/review`, `/assign` | `alert_reviews`, `alert_assignments`, `audit_events` |
| **8. Longitudinal & Audit Trail** | Clinician / Auditor | `/monitoring`, `/intelligence` | `GET /patients/{id}/timeline`, `GET /audit`, `GET /medications/intelligence/*` | `monitoring_schedules`, `reassessment_requests`, `audit_events`, `intelligence_*` |

## 2. Mandatory HC-04 Safety & Responsibility Invariants
1. **No silent promotion**: OCR drafts and ML-ranked candidates must never overwrite confirmed `patient_medications` without explicit human verification.
2. **Confidence & limitations**: Every alert and assessment displays confidence, missing-context limitations (e.g., missing eGFR/weight/allergies), and the mandatory `"Decision support only · clinician decides"` safeguard.
3. **Never claim "safe"**: When 0 alerts are found, the UI must state `"No issue found in what was seen"` because external medication lists may be incomplete.
4. **Isolated Competition Pipeline**: `backend/app/h4/` remains separate for official `evaluate.py` scoring and `submission/H4_predictions.csv` + `H4_resolution.csv` generation.
