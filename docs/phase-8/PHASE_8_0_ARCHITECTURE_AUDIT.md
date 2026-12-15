# Phase 8.0 — Prescription Intelligence Architecture Audit

**Baseline Commit:** `07ce4d6` (`origin/main`)  
**Scope:** Architecture audit and engineering specification only. No production code, migrations, tests, dependencies, or `backend/app/h4/` files were modified.

---

## 1. Existing Architecture Findings

### 1.1 Reusable Components (Verified in Baseline)

| Component | Exact File / Symbol | Existing Capability & Reuse Plan |
|---|---|---|
| **Document Metadata Model** | `backend/app/db/models/patient.py` (`PatientDocumentRow`) | Stores `id`, `organization_id`, `patient_id`, `uploaded_by`, `bucket_id`, `object_path`, `original_filename`, `content_type`, `size_bytes`, `sha256_hex`, `status` (`active`, `deleted`, `quarantined`), `created_at`, `deleted_at`. **Reuse as the canonical root record** for uploaded prescription files rather than creating a second file/storage table. |
| **Private Storage Service** | `backend/app/storage/service.py` (`upload_patient_document`, `list_patient_documents`, `create_document_download_url`, `_detect_mime`, `_safe_filename`) | Enforces `bind_rls_context` + `require_patient_access(..., "write"/"read")`, blocks archived patients (`409`), validates magic bytes (`%PDF-`, JPEG `\xff\xd8\xff`, PNG `\x89PNG\r\n\x1a\n`), checks extension vs content match, uploads to private Supabase bucket `patient-documents` at `{org_id}/{patient_id}/{document_id}_{filename}`, computes `sha256_hex`, records `AuditEventRow`, and generates short-lived signed URLs (`storage_signed_url_seconds`, default `120s`, max `300s`). |
| **Document API Router** | `backend/app/api/documents.py` (`upload_document`, `get_patient_documents`, `download_document`) | Exposes `POST /patients/{patient_id}/documents`, `GET /patients/{patient_id}/documents`, and `GET /patients/{patient_id}/documents/{document_id}/download` gated by `document.upload` and `document.read`. |
| **Document Upload UI** | `frontend/components/patient-documents.tsx` (`PatientDocuments`) | Handles PDF/JPEG/PNG client-side validation (`MAX_BYTES = 10 MB`), TanStack Query cache invalidation (`queryKeys.documents.patient(patientId)`), and signed-URL download. Will be extended to launch prescription OCR processing and open the side-by-side verification workspace. |
| **Medication Identity Resolver** | `backend/app/medications/resolver/service.py` & `contracts.py` (`ResolverInput`, `AdvancedResolutionResult`, `ResolvedCandidate`, `ConfidenceBreakdown`, `ResolutionOutcome`) | Resolves raw medication strings against the active published `MedicationCatalogueVersionRow`, returning ranked candidates, `ConfidenceBreakdown` (text similarity, ingredient/strength/formulation compatibility, calibrated confidence), `ResolutionOutcome` (`confirmed_automatically`, `candidate`, `ambiguous`, `unmatched`, `rejected`), and `requires_clinician_review`. |
| **Medication Normalizer** | `backend/app/engine/normalizer.py` (`parse_medication_input`, `StructuredMedicationParse`) | Parses dosage form, release tokens (`sr`, `er`, `xr`, `cr`, `mr`, etc.), route tokens, and strength/concentration expressions into normalized search keys + preserved attributes. |
| **Medication Reconciliation API** | `backend/app/api/reconciliation.py` (`SessionCreate`, `ItemCreate`, `MedicationReconciliationSessionRow`, `MedicationReconciliationItemRow`) | Supports clinician-reviewed reconciliation sessions (`draft`, `in_progress`, `needs_review`, `completed`, `cancelled`), match statuses (`unmatched`, `candidate`, `ambiguous`, `confirmed`, `rejected`), and explicit clinician decisions (`continue`, `start`, `stop`, `change`, `duplicate`, `not_taking`, `unable_to_verify`) before mutating `PatientMedicationRow` or `MedicationChangeRow`. |
| **Background Worker Pattern** | `backend/app/services/monitoring_worker.py` & `backend/app/main.py` (`lifespan`) | Provides an established pattern for PostgreSQL advisory-locked background processing with explicit physical connection ownership, sanitized operational status, and graceful lifespan shutdown. |
| **Core Configuration & Dependencies** | `backend/app/core/config.py` (`Settings`), `backend/pyproject.toml` | Currently includes `fastapi`, `sqlalchemy`, `alembic`, `supabase`, `rapidfuzz`, `jellyfish`, `httpx`, `groq>=0.11`. Storage upload limit defaults to `10 MB` (`storage_max_upload_bytes`). |

### 1.2 Missing Capabilities

1. **Prescription Document Typing & Processing Lifecycle:** `PatientDocumentRow` only tracks storage status (`active`, `deleted`, `quarantined`). There is no document classification (e.g., `prescription` vs general clinical document) or OCR/verification lifecycle tracking.
2. **Asynchronous OCR Job Queue:** No background job table, retry/backoff state, idempotency key, or worker loop for CPU-bound PDF/image preprocessing and OCR.
3. **Page Rendering & Spatial Provenance:** No PDF-to-page rasterization, image orientation/deskew metadata, or bounding-box storage (`bbox`) linking extracted text back to exact coordinates on a prescription page.
4. **Structured Prescription Extraction:** No deterministic parser or schema for extracting prescription headers (prescriber, clinic, prescription date, patient name) and medication line items (drug name, strength, dosage form, route, dose, frequency, duration, instructions).
5. **Human-in-the-Loop Verification & Side-by-Side UI:** No draft medication verification table, no clinician sign-off/rejection audit trail for extracted items, and no side-by-side image-vs-fields verification interface in Next.js.
6. **Reconciliation Bridge:** No automated creation of `MedicationReconciliationSessionRow` / `MedicationReconciliationItemRow` (or linkage to existing patient medications) from verified prescription drafts.
7. **OCR Evaluation Harness:** No standardized benchmark dataset, metrics runner (CER/WER, drug-name recall, latency, RAM), or CPU resource guardrails.

---

## 2. Proposed End-to-End Architecture

### 2.1 Eight-Stage Pipeline

```text
[1. Secure Upload] ──> [2. Job Dispatch & Preprocessing] ──> [3. OCR & Layout Extraction]
                                                                       │
[6. Clinician Side-by-Side Verification] <── [5. Identity Resolution] <── [4. Structured Parsing]
         │
         ▼
[7. Reconciliation & Patient Record Sync] ──> [8. Deterministic Safety Reassessment]
```

1. **Stage 1 — Secure Upload & Storage:** Reuse `upload_patient_document` (`POST /patients/{patient_id}/documents`) to validate magic bytes/size, store in private bucket `patient-documents`, persist `PatientDocumentRow`, and record an audit event.
2. **Stage 2 — Job Dispatch & Preprocessing:** Clinician (or upload option) enqueues a `PrescriptionProcessingJobRow` linked to `document_id`. Worker downloads bytes from Supabase Storage using `sha256_hex` verification, splits PDFs into pages (max page cap), normalizes DPI/orientation/contrast, and creates `PrescriptionPageRow` records.
3. **Stage 3 — OCR & Layout Extraction:** Runs local CPU OCR (benchmarked in Phase 8.2) per page, capturing raw text, line/word bounding boxes, and `ocr_confidence` into `PrescriptionExtractionRow`.
4. **Stage 4 — Structured Prescription Parsing:** Groups layout lines into header metadata and medication line items (`PrescriptionMedicationDraftRow`) using deterministic regex/heuristics first; optional LLM-assisted structuring (Phase 8.7 only) is strictly schema-validated, policy-gated, and flagged as `extraction_method="llm_assisted"`.
5. **Stage 5 — Medication Identity Resolution:** Each `PrescriptionMedicationDraftRow` is passed through the existing `backend/app/medications/resolver/service.py` (`ResolverInput`) against the active published catalogue version, storing `resolution_outcome`, `resolution_confidence`, and candidate IDs **without** altering `ocr_confidence`.
6. **Stage 6 — Human-in-the-Loop Side-by-Side Verification:** Clinician inspects the original prescription page alongside extracted fields and ranked resolver candidates, edits/confirms/rejects each draft item, and records a `PrescriptionVerificationRow`.
7. **Stage 7 — Reconciliation & Patient Record Sync:** Verified drafts feed into a `MedicationReconciliationSessionRow` (via `PrescriptionReconciliationRow`), comparing extracted medications against the patient's active `PatientMedicationRow` list to detect continuations, new starts, dose changes, or duplicates.
8. **Stage 8 — Deterministic Safety Reassessment:** Once reconciliation commits approved medication changes, `trigger_reassessment_request` (already used in `medications.py`) triggers the deterministic `app/engine/` safety assessment pipeline.

### 2.2 Explicit Document & Job State Machine

Processing state lives on `PrescriptionProcessingJobRow` (never overloading `PatientDocumentRow.status`):

- `uploaded` — `PatientDocumentRow` stored; no OCR job created yet.
- `queued` — `PrescriptionProcessingJobRow` created and waiting for worker pickup.
- `processing` — Worker holds advisory/row lock; preprocessing, OCR, parsing, and resolution running.
- `needs_review` — Extraction & identity resolution finished; awaiting clinician side-by-side verification (also entered if OCR confidence is low or items are ambiguous).
- `verified` — Clinician has reviewed and signed off (`PrescriptionVerificationRow`) all required draft items (or explicitly rejected invalid lines).
- `applied` — Verified items reconciled into `MedicationReconciliationSessionRow` / patient medication records and reassessment triggered.
- `failed` — Unrecoverable preprocessing/OCR error (sanitized error code/message stored; retryable via new job attempt).
- `rejected` — Clinician marked the entire document as unreadable, wrong patient, or non-prescription.

---

## 3. Proposed Database Contracts (Additive Tables)

All new tables link to `patient_documents.id` (`PatientDocumentRow`), use `UUIDPrimaryKeyMixin` / `GUID()` for PostgreSQL + SQLite compatibility, enforce `organization_id` and `patient_id` foreign keys with `ondelete="RESTRICT"` (preserving clinical history), and will ship with PostgreSQL RLS policies using `medisentry_can_access_patient(patient_id, ...)`.

1. **`prescription_processing_jobs` (`PrescriptionProcessingJobRow`)**
   - `id`, `organization_id`, `patient_id`, `document_id` (FK `patient_documents.id`), `requested_by` (FK `profiles.id`)
   - `status` (`queued`, `processing`, `needs_review`, `verified`, `applied`, `failed`, `rejected`)
   - `engine_name` (e.g., `paddleocr`, `tesseract`), `engine_version`, `attempt_count`, `idempotency_key`
   - `error_code`, `error_message_sanitized`, `started_at`, `completed_at`, `created_at`, `updated_at`
2. **`prescription_pages` (`PrescriptionPageRow`)**
   - `id`, `organization_id`, `patient_id`, `job_id` (FK `prescription_processing_jobs.id`), `page_number`
   - `width_px`, `height_px`, `dpi`, `rotation_deg`, `preprocess_profile`, `page_ocr_confidence`
   - `UNIQUE (job_id, page_number)`
3. **`prescription_extractions` (`PrescriptionExtractionRow`)**
   - `id`, `organization_id`, `patient_id`, `job_id`, `page_id` (FK `prescription_pages.id`)
   - `extraction_version`, `extractor_type` (`deterministic_layout`, `llm_assisted`), `raw_text`, `layout_json` (JSON/JSONB), `header_json` (prescriber, clinic, date, patient_name), `overall_ocr_confidence`, `created_at`
4. **`prescription_medication_drafts` (`PrescriptionMedicationDraftRow`)**
   - `id`, `organization_id`, `patient_id`, `job_id`, `extraction_id` (FK `prescription_extractions.id`), `page_number`, `line_index`
   - Extracted fields: `raw_line_text`, `medication_name`, `strength`, `dosage_form`, `route`, `dose`, `frequency`, `duration`, `instructions`, `bbox_json` (`[x1, y1, x2, y2]`)
   - Separated confidences: `ocr_confidence`, `extraction_confidence`, `resolution_confidence`
   - Resolver linkage: `catalogue_version_id`, `resolution_outcome`, `resolved_concept_id`, `resolved_product_id`, `candidates_json`
   - Clinician edit tracking: `review_status` (`pending`, `confirmed`, `edited`, `rejected`), `final_medication_name`, `final_strength`, `final_dose`, `final_frequency`, `final_route`, `final_duration`
5. **`prescription_verifications` (`PrescriptionVerificationRow`)**
   - Append-only clinician sign-off record: `id`, `organization_id`, `patient_id`, `job_id`, `verified_by` (FK `profiles.id`), `decision` (`approved`, `rejected`, `needs_reupload`), `patient_identity_confirmed` (bool), `notes`, `verified_at`
6. **`prescription_reconciliations` (`PrescriptionReconciliationRow`)**
   - Bridge record: `id`, `organization_id`, `patient_id`, `job_id`, `verification_id`, `reconciliation_session_id` (FK `medication_reconciliation_sessions.id`), `reassessment_request_id` (nullable FK `reassessment_requests.id`), `applied_by`, `applied_at`

---

## 4. Proposed API & Structured Extraction Contracts

### 4.1 Backend Endpoints (Gated by `require_permission` + `require_patient_access` + `bind_rls_context`)

- `POST /patients/{patient_id}/documents/{document_id}/prescription-jobs` — Enqueue OCR/extraction job (idempotent; requires `document.upload` or `medication.write`).
- `GET /patients/{patient_id}/prescription-jobs/{job_id}` — Poll job status, page metadata, extraction summary, and sanitized errors (`document.read`).
- `GET /patients/{patient_id}/prescription-jobs/{job_id}/pages/{page_number}/image` — Return short-lived signed URL or authorized image stream for side-by-side viewer (`document.read`).
- `PATCH /patients/{patient_id}/prescription-jobs/{job_id}/drafts/{draft_id}` — Clinician edits/confirms/rejects a single medication draft or selects a resolver candidate (`medication.write`).
- `POST /patients/{patient_id}/prescription-jobs/{job_id}/verify` — Record `PrescriptionVerificationRow` sign-off (`medication.write`).
- `POST /patients/{patient_id}/prescription-jobs/{job_id}/apply-reconciliation` — Create/populate `MedicationReconciliationSessionRow` and trigger reassessment (`medication.write`).

### 4.2 Confidence & Extraction Contract Rules

Every draft item MUST expose three distinct, non-blended scores:
1. `ocr_confidence` (`0.0–1.0`): Optical recognition certainty from the OCR engine.
2. `extraction_confidence` (`0.0–1.0`): Structural field parsing certainty (e.g., whether strength/frequency were cleanly parsed vs fallback).
3. `resolution_confidence` (`0.0–1.0`): Calibrated identity match certainty from `ConfidenceBreakdown.calibrated_confidence`.

Low confidence in any dimension flags `requires_clinician_review = true`; missing strength/dose stays `null` (never guessed).

---

## 5. Frontend Workflow & Side-by-Side Verification UX

Extend `frontend/components/patient-documents.tsx` and add a dedicated Prescription Verification workspace (`/patients/[id]/prescriptions/[jobId]` or modal/drawer route):
- **Upload Trigger:** In `PatientDocuments`, add a "Scan as Prescription" action on uploaded PDF/JPEG/PNG items to enqueue a job and navigate to the verification view.
- **Left Pane (Source Document Viewer):** Zoom, pan, rotate, page switcher, and bounding-box overlay (`bbox_json`) that highlights the source line on the prescription when a draft row is focused.
- **Right Pane (Structured Drafts & Resolver):**
  - Prescription header card (prescriber, date, patient-name match warning checkbox).
  - Editable medication draft table showing raw OCR text, parsed fields, separate OCR / Resolution confidence badges, and ranked `ResolvedCandidate` selector.
  - Explicit "Reject line" / "Confirm line" controls, followed by "Verify & Send to Reconciliation".
- **Reconciliation Handoff:** Opens the populated `MedicationReconciliationSessionRow` inside the existing reconciliation UI so clinicians make final `continue`/`start`/`stop`/`change` decisions.

---

## 6. OCR Benchmark Protocol (Phase 8.2)

Before committing to an OCR stack, benchmark candidates on a local synthetic/de-identified prescription test set (printed, skewed, low-light mobile photos, multi-column Indian prescriptions, 1–3 page PDFs):

| Candidate | Mode | Evaluation Focus |
|---|---|---|
| **PaddleOCR** | Local CPU | Printed + multi-line Indian brand/salt layouts, bounding boxes, memory footprint |
| **Tesseract (`pytesseract`)** | Local CPU baseline | Lightweight baseline CER/WER and speed comparison |
| **Layout-Aware Post-Processing** | Deterministic line/column clustering on OCR boxes | Prevents cross-column merging of drug name and unrelated frequencies |
| **Gated Cloud OCR / VLM** | Opt-in benchmark only (synthetic/non-PHI fixtures) | Upper-bound accuracy reference; never enabled for PHI without explicit policy & redaction gate |

**Metrics to Record:** Character Error Rate (CER), Word Error Rate (WER), Medication-Name Recall, Strength/Dosage Exact Match, p50/p95 latency per page, and Peak RSS Memory.

---

## 7. Security, Privacy & Threat Model

- **Storage & Access Control:** Documents remain in private Supabase Storage (`patient-documents`); all OCR worker downloads verify `sha256_hex` against `PatientDocumentRow`. Every new table enforces `organization_id` + `patient_id` + PostgreSQL RLS (`medisentry_can_access_patient`).
- **PHI & External API Boundary:** `groq>=0.11` is present in `backend/pyproject.toml`, but **no external LLM or cloud OCR call is permitted by default**. Stage 8.7 LLM-assisted structuring must be feature-flagged (`ENABLE_PRESCRIPTION_LLM_ASSIST=false` by default), opt-in, stripped of direct patient identifiers where feasible, and audited.
- **Adversarial / Prompt-Injection Defense:** OCR text from untrusted uploaded documents is treated strictly as untrusted data. Any LLM structuring call (8.7) must use strict JSON schema validation (`extra="forbid"`), bounded field lengths, and never trigger tool calls or alter clinical safety rules.
- **Auditability:** Job creation, page access, draft edits, clinician sign-off, and reconciliation handoff all emit append-only `AuditEventRow` records.

---

## 8. Clinical Safety Boundaries

1. **Confidence Separation:** OCR confidence, medication identity confidence, and clinical safety approval are strictly separate concepts and UI indicators.
2. **No Guessing / No Silent Creation:** Unreadable dosages remain blank/`null` for clinician entry. No `PatientMedicationRow` is ever created or modified automatically by OCR or AI.
3. **Authoritative Deterministic Engine:** `backend/app/engine/` remains the sole authority for clinical safety alerts, contraindications, and severity prioritization.
4. **Competition Isolation:** `backend/app/h4/` and its evaluator remain completely isolated and untouched.

---

## 9. Performance Constraints, Dependencies, Roadmap & Release Gates

### 9.1 Hardware Constraints (16 GB RAM Laptop, Integrated Graphics)
- Run OCR in **CPU-only mode** with bounded worker concurrency (`1` active OCR job at a time via PostgreSQL advisory/job lock) to prevent OOM alongside Next.js, FastAPI, and PostgreSQL.
- Cap PDF rasterization (e.g., max `10` pages per prescription, `200–300 DPI` grayscale/RGB) and release image buffers immediately after each page.
- Lazy-load OCR models inside the worker process only when a job runs, with configurable unload/idle behavior if needed.

### 9.2 Recommended Dependencies (To Evaluate & Add in 8.1–8.3, Not Installed in 8.0)
- **PDF/Image Preprocessing:** `pymupdf` (`fitz`) or `pdf2image` + `pillow` + `opencv-python-headless` (or `numpy`/`pillow` lightweight pipeline).
- **Local OCR (pending 8.2 benchmark):** `paddleocr` + `paddlepaddle` (CPU) and/or `pytesseract` (with Tesseract binary).

### 9.3 Ordered Phase 8 Roadmap (`8.1–8.9`)

- **Milestone 1 (Core Document & Deterministic Extraction Pipeline):**
  - **8.1:** Database schema & Alembic migration (`prescription_*` tables + RLS policies) + job/storage worker foundation.
  - **8.2:** CPU OCR Benchmark & preprocessing pipeline selection (PaddleOCR vs Tesseract + layout grouping).
  - **8.3:** Deterministic structured prescription parser & `PrescriptionMedicationDraftRow` persistence.
  - **8.4:** Medication identity resolution integration (`resolver/service.py`) + API endpoints for jobs & drafts.
- **Milestone 2 (Verification UX, Reconciliation, Hardening & Release):**
  - **8.5:** Side-by-side clinician verification UI (`frontend`) with bounding-box highlighting and candidate selection.
  - **8.6:** Reconciliation bridge (`PrescriptionReconciliationRow` -> `MedicationReconciliationSessionRow` -> reassessment trigger).
  - **8.7:** Optional, policy-gated LLM-assisted layout/parsing fallback (strictly schema-validated, non-authoritative).
  - **8.8:** Security, RLS, prompt-injection, and failure-recovery testing.
  - **8.9:** End-to-end verification, 16 GB RAM resource profiling, and Phase 8 release gate.

### 9.4 Key Risks & Release Gates
- **Risk:** Poor handwriting / crumpled mobile photos causing false drug names. **Gate:** Mandatory clinician sign-off (`PrescriptionVerificationRow`) + low-confidence highlighting before reconciliation.
- **Risk:** High RAM usage from PaddleOCR/PDF rendering on 16 GB CPU laptop. **Gate:** Benchmark peak RSS < 2.5 GB for worker + single-job concurrency limit verified in 8.2/8.9.
- **Risk:** Cross-patient data leak via OCR job or page endpoints. **Gate:** Live PostgreSQL RLS tests + FastAPI `require_patient_access` tests on every new endpoint.
