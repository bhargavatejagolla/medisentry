# MediSentry — Live System & Repository Gap Analysis

## 1. Live Database Audit Findings (Supabase PostgreSQL at `0027_phase9_rls_active`)

| Table / Area | Live Count / State | Impact Observed in Screenshots | Root Cause & Remediation Required |
| :--- | :--- | :--- | :--- |
| `medication_catalogue_versions` / `medication_products` | `0` versions / `0` products | `/medications` shows *"No active published catalogue version available"* and `paracetamol` returns 0 results. | Ingestion pipeline (`scripts/ingest_datasets.py`) has not been executed and published into live Supabase. Must run ingestion + publish a versioned catalogue snapshot. |
| `clinical_sources` vs `evidence_sources` | `clinical_sources`: `0` (`clinical_evidence`: `4`) vs `evidence_sources`: `2` | `/intelligence` shows 2 approved sources while `/safety` shows *"No clinical sources"*! | **Split evidence stores**: `/safety` queries Phase 5.1 `clinical_sources` (`/clinical-evidence/sources`), while `/intelligence` queries Phase 9.5 `evidence_sources` (`/medications/intelligence/evidence/sources`). Unify or bridge both views and label demo references clearly as synthetic/demo. |
| `intelligence_model_registry` | `0` rows | `/intelligence` shows *"No models registered in database yet"* / unavailable. | Register, evaluate, approve, and deploy the signed `ranker_model.pkl` artifact into PostgreSQL `intelligence_model_registry` so DB-backed ML governance is active. |
| `prescription_processing_jobs` | `0` rows | OCR intake journey is not yet demonstrated in the live UI. | `SUPABASE_SECRET_KEY` is unset in `backend/.env` for private storage uploads, `worker_runner` is not running, and no synthetic prescription image/PDF has been uploaded yet. Also elevate Prescription Upload & Review to a clear top-level workflow step. |
| `patients` & `alerts` | `3` synthetic patients / `8` alerts | Overview shows `3` patients and `8` open alerts, but lacks prioritized next-action guidance per role. | Build role-specific prioritized queues (Clinician vs Pharmacist vs Intake vs Admin vs Auditor). |

## 2. Backend RBAC & Workflow Gaps
1. **Missing Granular Roles**: `0003` only seeds `organization_administrator`, `clinician`, `reviewer`, `platform_administrator`. Missing dedicated `pharmacist`, `intake_staff`, `governance_reviewer`, and read-only `auditor` roles.
2. **Clinician `alert.review` Gap**: Currently `clinician` has `alert.read` but **not** `alert.review`, preventing clinicians from acknowledging/resolving alerts on `/alerts/[id]`.
3. **Admin Over-Permissioning**: `organization_administrator` currently inherits `patient.read`/`patient.create`/`patient.update` in `0003`. Administrative roles should be separated from clinical chart modification by default.
4. **Staff Invitation Lifecycle**: `POST /roles/members` requires the staff member to have already signed in once; a proper expiring single-use email invitation table/flow is not yet built.

## 3. Frontend & UX Gaps
1. **Role-Specific Dashboards**: `/` renders one generic Overview instead of task-oriented views for Clinician, Pharmacist, Intake/OCR, Admin, and Auditor.
2. **Patient 360° & OCR Discoverability**: `PatientDocuments` and `PatientMedicationReconciliation` live inside `/patients/[id]`, but there is no top-level **Prescription Intake / OCR Queue** view or guided multi-doctor reconciliation flow.
3. **Next.js 16 Console Error**: Reported `"This library called use() to suspend in a previous render"` in dev mode — needs call-stack capture and verification under `next dev` / Playwright.
4. **Analytics Route**: `/analytics` is marked `Planned` in `navigation.ts`.
