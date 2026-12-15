# Phase 8.6 & 8.7 — Combined Architecture Audit

**Baseline Commit:** `885e1ff` (`origin/main`)  
**Scope:** Static audit of existing prescription backend, authorization, RLS, Groq integration, and Next.js frontend before implementing Phase 8.6 (Human Verification Workspace) and Phase 8.7 (AI-Assisted Explanation).

---

## 1. What Already Exists
- **Prescription ORM (`backend/app/db/models/prescription.py`):** `PrescriptionProcessingJobRow`, `PrescriptionPageRow`, `PrescriptionExtractionRow`, `PrescriptionMedicationDraftRow` (includes `final_*`, `reviewed_by`, `reviewed_at`, `review_status`, `resolved_concept_id`, `resolved_product_id`), `PrescriptionVerificationRow`, `PrescriptionReconciliationRow`, and `PrescriptionReconciliationAnalysisRow`.
- **Pipelines (`backend/app/prescriptions/`):** `ocr/`, `extraction/`, `resolution/`, `reconciliation/`, and `worker.py`.
- **APIs (`backend/app/api/prescriptions.py`):** Job enqueue/list/detail, extractions, resolutions, and Phase 8.5 reconciliation analysis.
- **Authorization & Audit:** `require_permission`, `require_patient_access`, `bind_rls_context`, and `AuditEventRow` (`record_event`), with `patient.update` / `document.read` / `document.upload` RBAC permissions.
- **Groq Client (`backend/app/intelligence/groq_client.py`):** Existing `format_alert_prose` using `llama-3.3-70b-versatile`, `GROQ_TIMEOUT=8`, `GROQ_ENABLED=false` default, and a basic medication-name presence check.
- **Frontend (`frontend/`):** Next.js App Router (`patients/[id]/page.tsx`, `components/patient-documents.tsx`, `lib/api.ts`, TanStack Query, Zod).

## 2. Gaps & Migration Decision for Phase 8.6
- **Field-Level Review History:** `PrescriptionMedicationDraftRow` only stores latest `final_*` values; it cannot reconstruct who changed a field, from what previous value, with what reason, or at which bounding box.
- **Optimistic Concurrency & Idempotency:** Drafts and review actions need `event_version` / `idempotency_key` protection so concurrent clinician edits return `409 Conflict` and retries do not duplicate events.
- **Database Migration (`0025_phase8_review_events`):** Add one append-only table `prescription_review_events` with `organization_id`, `patient_id`, `job_id`, `draft_id`, `reviewer_id`, `event_type`, `field_name`, `previous_value_json`, `new_value_json`, `reason`, `source_page`, `source_bbox_json`, `extraction_version`, `catalogue_version_id`, `event_version`, `idempotency_key`, `created_at`, plus patient-level append-only RLS (`SELECT`, `INSERT`, `no_update`, `no_delete`).

## 3. Groq Limitations (Addressed in Phase 8.7 After 8.6 Gate)
- `groq_client.py` currently only checks that medication names survive in prose; it does not enforce structured JSON schemas, validate evidence IDs, block invented dosages/severities, or strip patient identifiers. Phase 8.7 will harden this behind `prescription_explainer.py`, `evidence_pack.py`, `safety_validator.py`, and `reference_retriever.py` only after Phase 8.6 passes its release gate.
