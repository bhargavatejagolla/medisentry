# Phase 8.5 — Architecture & Reconciliation Schema Audit

**Baseline:** Phase 8.4.1 Hardened (`test_phase8_resolution.py` passing)  
**Scope:** Static audit of existing patient medication, reconciliation, verification, and audit infrastructure before implementing Phase 8.5.

---

## 1. Existing Models & Infrastructure Reused
- **`PatientMedicationRow` (`backend/app/db/models/medication.py`):** Tracks `status` (`active`, `discontinued`, `on_hold`, `unknown`, `historical`), `verification_status` (`unknown`, `unconfirmed`, `verified`, `rejected`), `concept_id`, `original_name`, `normalized_name`, `strength`, `dose`, `route`, `frequency`, `start_date`, `end_date`, `discontinued_at`, `discontinuation_reason`, and `source`.
- **`MedicationReconciliationSessionRow` & `MedicationReconciliationItemRow`:** Existing clinician-reviewed reconciliation workflow (`backend/app/api/reconciliation.py`).
- **`PrescriptionVerificationRow` & `PrescriptionReconciliationRow` (`backend/app/db/models/prescription.py`):** Track prescription-level approval (`decision`, `patient_identity_confirmed`) and reconciliation handoff (`verification_id`, `reconciliation_session_id`).
- **`AuditEventRow` & `bind_rls_context` / `require_patient_access`:** Existing organization/patient isolation and append-only audit trail.

## 2. Schema Gap & Minimal Migration Decision
- `PrescriptionReconciliationRow` requires both `verification_id` (NOT NULL) and `reconciliation_session_id` (NOT NULL) with `UNIQUE(job_id)`.
- However, Phase 8.5 analysis must run **both before and after** verification so unverified or incomplete prescriptions still surface explicit `awaiting_verification` / `incomplete_information` findings without silently excluding them, and must preserve **immutable versioned snapshots**.
- **Decision:** Add one minimal, append-only table `prescription_reconciliation_analyses` (`PrescriptionReconciliationAnalysisRow`, migration `0024_phase8_recon_analyses`) with `analysis_version`, `verification_gate_passed`, `patient_history_incomplete`, `summary_json`, `findings_json`, and strict patient-level RLS (`SELECT`, `INSERT`, `no_update`, `no_delete`).
- Phase 8.5 never mutates `PatientMedicationRow`.
