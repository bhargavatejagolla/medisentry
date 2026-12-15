# Phase 8.8.0 — Architecture & Integration Audit (`PHASE_8_8_ARCHITECTURE_AUDIT.md`)

**Baseline audited:** `main` at commit `218a074` (extending `1fe2748` with Groq settings, structured JSON mode, and Unicode whitespace dose normalization).  
**Scope:** Phase 8.1–8.7 end-to-end architecture, API contracts, database/RLS boundaries, document/OCR preservation, AI safety boundaries, external reference adapters, and HC-04 isolation.

---

## 1. System Connectivity Map (Verified in Source)

| Stage | Backend Module / Route | Database / Storage | Frontend Integration | Status |
|---|---|---|---|---|
| **Upload & Private Storage** | `backend/app/api/documents.py`, `backend/app/storage/service.py` | `patient_documents`, Supabase private bucket `patient-documents` (SHA-256 stored) | `api.getPatientDocumentDownload` | **Connected** |
| **Job Enqueue & Worker** | `POST /patients/{patient_id}/documents/{document_id}/prescription-jobs`, `backend/app/prescriptions/service.py`, `worker.py` | `prescription_processing_jobs` (idempotency key, active-job 409 guard) | `prescriptionReviewApi.enqueueJob`, `listJobs` | **Connected** (see High #3) |
| **OCR & Extraction** | `backend/app/prescriptions/ocr/`, `backend/app/prescriptions/extraction/service.py` | `prescription_pages`, `prescription_extractions`, `prescription_medication_drafts` | Displayed in `DocumentViewer` & `MedicationDraftCard` | **Connected** |
| **Medication Resolution** | `backend/app/prescriptions/resolution/`, `POST /prescription-jobs/{job_id}/resolve` | Candidate snapshots on `prescription_medication_drafts` | `CandidateComparison` | **Connected** |
| **Reconciliation Analysis** | `backend/app/prescriptions/reconciliation/service.py`, `POST /reconciliation-analysis` | `prescription_reconciliation_analyses` (read-only findings; no `patient_medications` mutation) | `ReconciliationFindings` | **Connected** |
| **Clinician Review & Verification** | `backend/app/prescriptions/review/service.py`, `PATCH /fields/{field_name}`, `POST /candidate`, `/decision`, `/verification`, `/request-reupload` | `prescription_review_events` (append-only, `event_version` CAS, `idempotency_key`), `prescription_verifications` | `PrescriptionReviewWorkspace`, `VerificationFooter`, `ReviewHistory` | **Connected** |
| **AI Explanation Layer** | `backend/app/intelligence/prescription_explainer.py`, `safety_validator.py`, `reference_retriever.py`, `POST /ai-explanation` | Stateless over `PrescriptionEvidencePack` + `_APPROVED_REFERENCES`; deterministic fallback on failure | `AiExplanationPanel` | **Connected** (see High #1, #2) |
| **External Medication Adapters** | `backend/app/medications/ingestion/adapters/` (`az_india_csv.py`, `medicine_248k_csv.py`, `drugsetu_live.py`, `openfda.py`, `dailymed.py`) | Staged via `backend/app/medications/ingestion/service.py` | Catalogue search/review APIs | **Isolated / Staged** |
| **HC-04 Competition Path** | `backend/app/h4/` | Isolated from product tables | None | **Untouched** (`804b11b`, clean `git status`) |

---

## 2. Invariant Verification

- **Original Documents & Raw OCR Preserved:** `upload_patient_document` stores original bytes in private bucket `patient-documents` with `sha256_hex`. `worker.py` verifies `sha256_hex` before OCR (`download_document_bytes_verified`). Raw OCR pages and extraction versions are persisted separately in `prescription_pages` and `prescription_extractions`.
- **No Premature Patient Medication Mutation:** OCR, extraction, identity resolution, reconciliation analysis, and AI explanation do **not** insert or modify `patient_medications`.
- **HC-04 Evaluator Untouched:** `git status --short backend/app/h4` is clean; last commit on `backend/app/h4` is `804b11b`.
- **Authorization & RLS Binding:** All prescription and document routes require `get_current_user`, `require_permission(...)`, `bind_rls_context(...)`, and `require_patient_access(...)` (`read` or `write`), and reject archived patients with `409`.

---

## 3. Audit Findings (Classified by Severity)

### CRITICAL
*None identified in the Phase 8.1–8.7 authorization, patient-isolation, or medication-mutation boundaries.*

### HIGH

1. **[P0] AI Explanation Claim Validation Is Not Strictly Evidence-Bound**
   - **Files:** `backend/app/intelligence/safety_validator.py`, `backend/app/intelligence/prescription_explainer.py`, `backend/app/intelligence/prompt_registry.py`
   - **Finding:** `validate_ai_explanation` validates `finding_id`, `supporting_evidence_ids`, non-empty `uncertainties`, 7 `_PROHIBITED_PHRASES`, and numeric `_DOSE_OR_STRENGTH_RE` tokens. It does **not** prevent an LLM from inventing non-numeric clinical rationales, adverse-effect claims, or ungrounded contraindications inside `summary`, `established_findings[].explanation`, or `clinician_review_questions`.
   - **Remediation:** Construct `established_findings` explanations deterministically from approved rule output (or enforce strict evidence-bound claim verification) so Groq only simplifies plain-language wording and explains terminology without inventing clinical rationale.

2. **[P0] Governed Clinical Reference Library Lacks Full Provenance & Lifecycle Metadata**
   - **Files:** `backend/app/intelligence/reference_retriever.py`, `backend/app/intelligence/schemas.py`
   - **Finding:** `_APPROVED_REFERENCES` currently contains 3 local policy/abbreviation passages (`ref-abbr-freq-v1`, `ref-recon-strength-v1`, `ref-recon-hist-v1`). `ReferencePassage` lacks `source_location`, `publication_date`, `licensing`, `clinical_applicability`, `review_date`, and `expiry_date`, and does not filter out expired references.
   - **Remediation:** Extend `ReferencePassage` with full governance metadata and enforce active/unexpired status filtering before references are passed to AI prompts.

3. **[P1] No Prescription Worker Loop in App Lifespan & Missing Concurrency / Failure Stress Tests**
   - **Files:** `backend/app/main.py`, `backend/app/prescriptions/worker.py`, `backend/app/prescriptions/review/service.py`, `backend/app/prescriptions/review/schemas.py`
   - **Finding:**
     - `main.py` lifespan starts `start_monitoring_worker()`, but no background prescription worker loop drains queued `prescription_processing_jobs`.
     - `review/service.py` enforces `expected_event_version` optimistic locking and catches `IntegrityError` (`409`), but `review/schemas.py` does not carry `expected_extraction_version` to guard against stale extraction versions during concurrent re-extraction.
     - Existing tests do not yet cover simultaneous clinician edit races, stale extraction versions, storage download outages, or missing document pages end-to-end.
   - **Remediation:** Add `expected_extraction_version` validation where applicable, and add concurrency/failure resilience tests in Phase 8.8.4 and 8.8.6.

### MEDIUM

4. **Upload Validation Lacks PDF Page-Count Enforcement & `health_db` Exposes Raw Exception Text**
   - **Files:** `backend/app/storage/service.py`, `backend/app/main.py`
   - **Finding:** `upload_patient_document` validates magic bytes, file extension, declared MIME type, and `storage_max_upload_bytes`, but does not check PDF page limits or corrupt PDF structure at upload time. In `main.py` line 64, `health_db` returns `f"DB unavailable: {exc}"`, which can expose internal database error details.
   - **Remediation:** Sanitize `health_db` error responses and add PDF page-count / malformed-PDF validation tests in Phase 8.8.6.

5. **Frontend API Client Uses `/verification` Instead of Dedicated `/request-reupload` Endpoint**
   - **Files:** `frontend/lib/prescription-review-api.ts`, `backend/app/api/prescriptions.py`
   - **Finding:** Backend exposes `POST /prescription-jobs/{job_id}/request-reupload` and `GET /prescription-jobs/{job_id}/review/history`, while `prescription-review-api.ts` routes `needs_reupload` through `POST /verification` and reads history from `GET /review`. Both work functionally, but contract alignment should be verified.

### LOW

6. **Unified Phase 8.8 Validation Benchmarks & Red-Team Suites Not Yet Created**
   - **Files:** `backend/tests/`
   - **Finding:** Individual unit/integration tests exist for Phase 8 modules, but `prescription-validation-v1` (with CER/WER, field-level accuracy, abstention quality, medication resolution edge cases, AI red-team suite, and security/reliability gate) is not yet implemented.

---

## 4. Recommended Next Step (Before Phase 8.9)

Per the Phase 8.8 execution plan:
1. Review and confirm this **8.8.0 Architecture Audit**.
2. Address **P0 #1** (strictly evidence-bound AI explanations), **P0 #2** (governed reference metadata), and **P1 #3** (review concurrency/extraction-version resilience) before/during the Phase 8.8 validation buildout.
3. Proceed sequentially through **8.8.1 (`prescription-validation-v1`) → 8.8.2 (OCR/extraction) → 8.8.3 (resolution/reconciliation) → 8.8.4 (human review) → 8.8.5 (AI red-team) → 8.8.6 (security/reliability) → 8.8.7 (release gate)**.
