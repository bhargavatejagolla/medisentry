# MediSentry Phase 1.2 — Patient Health Profile & Medical Records

## Scope delivered

### Patient-facing experience
- Added a dedicated patient health profile panel to `/portal`.
- Displays linked-record demographics and available profile values: preferred/display name, date of birth, recorded age, recorded weight, eGFR, allergy knowledge state, and pregnancy status.
- Added structured medical-history views for conditions, allergies, and observations/measurements.
- Shows source, recorded/observed date, clinical status, severity, and verification state where available.
- Added patient-submission forms for conditions, allergies, and health observations.
- Added loading, retry, empty, validation, success, and error states.
- Clearly explains that patient-submitted information is unverified and does not overwrite clinician records.

### Backend integration
- Extended `GET /portal/patients/{patient_id}` with linked-record profile fields.
- Added `GET /portal/patients/{patient_id}/health-context`.
- Added patient self-report endpoints:
  - `POST /portal/patients/{patient_id}/health-context/conditions`
  - `POST /portal/patients/{patient_id}/health-context/allergies`
  - `POST /portal/patients/{patient_id}/health-context/observations`
- Every route requires the authenticated user's active, verified, non-revoked patient link.
- All record queries are scoped to both patient ID and the linked organization.
- Patient-created entries are forced server-side to `source=patient_reported` and `verification_status=unconfirmed`; callers cannot override those fields because request schemas forbid extra fields.
- Patient reports are persisted in the existing clinical tables, so authorized staff workspaces can review them without duplicating data.
- Each patient report creates an append-only audit event containing provenance metadata rather than copying the full clinical content into the audit log.

### Row-level security
Added Alembic migration `0032_patient_portal_context` with narrow PostgreSQL policies:
- A security-definer predicate confirms a verified, non-revoked patient-user link for the exact patient and organization.
- Authenticated users can discover active organizations for onboarding without needing an organization membership.
- Patients can select their own linked patient row, medication rows, document metadata, conditions, allergies, observations, assessments, and only reviewed/closed alert rows.
- Patients can insert only their own patient-reported, unconfirmed conditions, allergies, and observations.
- Patients can insert prescription document metadata only for their own verified linked record; upload bytes remain validated by FastAPI and stored through the existing server-side storage workflow.
- Patient audit inserts are limited to real rows owned by the current user and the supported patient-portal event types.
- No patient self-service UPDATE, verification, refutation, or DELETE policy was added for clinical records.

### Clinical safety integration
- Patient-reported measurements remain visible in the longitudinal context but are excluded from dosing/renal demographic inputs until the care team confirms the submitted observation.
- Context observations now carry source and verification metadata.
- Active contraindication diagnoses now require `verification_status=confirmed`.
- Unconfirmed conditions generate a low-severity verification prompt rather than a confirmed contraindication.
- Unconfirmed allergy records continue to produce explicitly uncertain review cautions, not confirmed-allergy findings.
- This prevents patient-submitted weight or diagnosis data from silently becoming verified clinical facts.

## Validation

- `python -m py_compile` passed for all changed Python modules and the new migration.
- Alembic migration suite: `3 passed`.
- Full migration chain successfully upgraded a fresh disposable SQLite database through `0032_patient_portal_context`.
- Direct Pydantic payload checks passed for condition, allergy, weight, and blood-pressure submissions; invalid numeric/text combinations were rejected.
- Direct clinical-context safety check passed: patient-reported weight remained visible but did not replace the clinical weight input; patient-reported asthma produced a low-severity verification prompt and did not trigger the confirmed contraindication rule.
- Full `tests/unit/test_phase_5_4_context.py` collection remains blocked in this environment because `jellyfish` is missing from the installed Python environment.
- Frontend typecheck/build remains blocked because frontend dependencies (`react`, `zod`, `lucide-react`, Next.js types) are not installed in this extracted environment. The global TypeScript compiler reports dependency/type-resolution failures; no successful frontend build is claimed.
- PostgreSQL RLS behavior still requires a live Supabase/PostgreSQL integration test. SQLite intentionally skips PostgreSQL policy DDL.

## Files changed

- `backend/app/api/portal.py`
- `backend/app/clinical/context.py`
- `backend/app/clinical/contraindications.py`
- `backend/app/clinical/engine/orchestrator.py`
- `backend/app/api/clinical_intelligence.py`
- `backend/app/services/assessment_service.py`
- `backend/migrations/versions/0032_patient_portal_self_service_context.py`
- `backend/tests/unit/test_phase_5_4_context.py`
- `frontend/app/portal/page.tsx`
- `frontend/components/patient-health-records.tsx`

## Not included / next work

- Editable demographic/contact details and emergency contacts (requires a dedicated patient-owned profile/contact contract and staff review workflow).
- Patient-facing document download/view with signed URL authorization.
- Care-team directory and appointment management.
- Prescription OCR progress details and verified-medication lifecycle improvements.
- Consent management and patient-visible access history.
- Full browser E2E across patient, pharmacist, and clinician accounts.
- Direct endpoint persistence check passed: a verified patient link could create a patient-reported condition; the row was persisted as unconfirmed with the authenticated patient as recorder, and an audit event was created.
- PostgreSQL Alembic offline SQL generation completed successfully through revision `0032_patient_portal_context`; live PostgreSQL policy execution was not available here.
