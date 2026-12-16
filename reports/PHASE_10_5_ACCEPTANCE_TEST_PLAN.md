# Phase 10.5 — Master Acceptance Test Plan

## 1. Role-Based Security & Isolation Matrix (Automated API + Live PostgreSQL RLS)
| Test Case | Actor | Expected Result | Verification Layer |
| :--- | :--- | :--- | :--- |
| Patient reads own linked record | Patient A | `200 OK` (verified meds & reviewed alerts only) | FastAPI + PostgreSQL RLS |
| Patient requests Patient B ID | Patient A | `403` / `404` | FastAPI + PostgreSQL RLS |
| Patient attempts `POST /prescription-jobs/{id}/verification` | Patient A | `403 Forbidden` | FastAPI `require_permission` |
| Pharmacist verifies OCR candidate & reconciles | Pharmacist | `200/201` + append-only `prescription_review_events` | FastAPI + DB |
| Pharmacist attempts `POST /patients/{id}/assessments` or final clinical resolution | Pharmacist | `403` (unless clinician permission granted) | FastAPI `require_permission` |
| Clinician runs assessment & resolves alert | Clinician | `200/201` + `assessments`, `alerts`, `alert_reviews` persisted | FastAPI + DB |
| Cross-organization access attempt | Org A Staff → Org B Patient | `403` / `404` + `0` rows under `NOBYPASSRLS` | Live Supabase PostgreSQL RLS |

## 2. End-to-End 3-Role HC-04 Scenario (Playwright + Live Backend + DB)
1. **Setup**: Synthetic patient `[SYNTHETIC] Multi-Doctor Case` in `MediSentry Demo Hospital` with 3 prescription files (Physician, Specialist, OPD) containing brand/misspelled/combo drugs (`Glycomet-GP 1`, `Tab Metfomin 500`, `Ibuprofen 400`) and `eGFR = 28`.
2. **Patient Flow (`/portal`)**: Patient signs in → views own record → uploads 3 prescriptions with prescriber/date metadata → sees `queued` / `processing` / `needs_review` status.
3. **OCR & Extraction (`worker_runner`)**: Worker extracts rows with provenance; uncertain match remains `pending_review` (never auto-confirmed).
4. **Pharmacist Flow (`/pharmacy` / `/patients/[id]/prescriptions/[jobId]/review`)**: Pharmacist compares original image vs extracted draft → resolves `Metfomin` → `metformin`, flags duplicate `metformin` across `Glycomet-GP 1`, imports into reconciliation, escalates concern.
5. **Clinician Flow (`/clinical` / `/patients/[id]` / `/alerts/[id]`)**: Clinician sees consolidated multi-doctor history → runs safety assessment → inspects renal stop (`eGFR 28 < 30`) + duplicate therapy + approved evidence → records decision & rationale.
6. **Negative & Failure Scenarios**: Unreadable scan (`failed` OCR job recoverable via re-upload), expired evidence excluded, missing eGFR explicitly flagged in limitations, and 0-alert list states `"No issue found in what was seen"` (never `"safe"`).
