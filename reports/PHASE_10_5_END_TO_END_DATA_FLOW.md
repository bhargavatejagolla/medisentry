# Phase 10.5 — End-to-End Domain Data Flow

## 1. Complete 15-Stage Pipeline Trace

| Stage | Trigger | API / Worker | Database Writes & State Transition | Actor & Permission | Failure / Retry & Audit |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **1. Patient Identity** | Patient signs in or staff registers patient | `GET /auth/me`, `POST /patients` | `profiles`, `patients`, `patient_access` (`care_lead`) | Staff (`patient.create`) or linked Patient | Audit: `patient.create` |
| **2. Prescription Upload** | Patient or staff uploads PDF/image | `POST /patients/{id}/documents` | Private Supabase Storage + `patient_documents` | Staff (`patient.update`) or Patient (`patient.own.document.upload`) | **Gap**: requires `SUPABASE_SECRET_KEY` + prescriber/date metadata UI |
| **3. OCR Job Queue** | Create processing job for document | `POST /documents/{docId}/prescription-jobs` | `prescription_processing_jobs` (`status='queued'`) | Staff (`patient.update`) / Patient | Idempotent job creation; stale lock reclaim |
| **4. OCR & Extraction** | `worker_runner` polls queued jobs | `app.prescriptions.worker_runner` | `prescription_extraction_runs`, `prescription_medication_drafts` (`status='pending_review'`) | Background worker | Retry with `attempt_count`; OCR error recorded without mutating patient meds |
| **5. Candidate Resolution** | Worker or pharmacist triggers resolve | `POST /prescription-jobs/{jobId}/resolve` | `prescription_candidate_resolutions` (`outcome`: `candidate`/`ambiguous`/`unmatched`) | Worker / Pharmacist | Never auto-confirms `patient_medications` |
| **6. Pharmacist Verification** | Pharmacist compares original vs draft | `POST .../drafts/{d}/candidate`, `/decision`, `/verification` | `prescription_review_events` (append-only) | Pharmacist (`patient.update`) | Preserves original extracted text + rationale |
| **7. Medication Reconciliation** | Pharmacist/clinician reconciles sources | `POST /reconciliation/{id}/items/import`, `/complete` | `medication_reconciliation_sessions`, `patient_medications` | Pharmacist / Clinician (`patient.update`) | Detects duplicates & conflicting strengths across prescribers |
| **8. Clinical Context** | Clinician updates eGFR/weight/pregnancy/conditions | `POST /patients/{id}/clinical/*` | `patient_conditions`, `patient_allergies`, `clinical_observations` | Clinician (`patient.update`) | Triggers `reassessment_requests` |
| **9. Safety Assessment** | Clinician runs assessment | `POST /patients/{id}/assessments` | `assessments`, `assessment_medication_snapshots`, `alerts` | Clinician (`assessment.run`) | Deterministic rules + missing-data limitations |
| **10. Evidence Grounding** | Assessment / Intelligence lookup | `EvidenceRegistry.retrieve()` | Reads `evidence_sources` / `evidence_chunks` | Authenticated caller | **Gap**: unify `/safety` (`clinical_sources`) & `/intelligence` (`evidence_sources`) |
| **11. Clinician Review** | Clinician investigates alert | `POST /alerts/{id}/review` | `alert_reviews` (append-only), `alerts.status` | Clinician / Pharmacist (`alert.review`) | Optimistic concurrency + mandatory reason |
| **12. Patient View** | Patient checks reviewed meds/alerts | *Proposed `/portal` endpoints* | Reads verified `patient_medications` & reviewed alerts | Patient (`patient.own.read`) | **Missing**: `/portal` + `patient_user_links` |

## 2. Missing Transitions Identified
1. **Patient → Document Upload → Pharmacist Queue**: No `/portal` UI or `patient_user_links` yet.
2. **Prescription Upload Metadata**: `patient_documents` needs explicit UI fields for `prescriber_name`, `specialty`, `facility`, and `prescription_date` so multi-doctor provenance is visible in reconciliation.
3. **Pharmacist Verification → Reconciliation Auto-Import**: Verified prescription drafts should seamlessly feed `POST /reconciliation/{id}/items/import` with source provenance intact.
