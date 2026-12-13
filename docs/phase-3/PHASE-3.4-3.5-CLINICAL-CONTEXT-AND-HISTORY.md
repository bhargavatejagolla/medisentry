# MediSentry — Phase 3.4–3.5 Clinical Context & History

## Scope

This implementation batch adds structured, provenance-aware patient clinical context and a longitudinal encounter/timeline workflow on top of the Phase 2 security foundation and Phase 3 patient workspace.

## Phase 3.4 — Clinical Context Management

### Structured records

- Diagnoses/conditions: name, optional coding system/code, clinical status, verification status, source, onset/resolution dates, notes, recorder and recorded timestamp.
- Allergies: substance, reaction, severity, clinical status, verification status, source, onset date, notes, recorder and recorded timestamp.
- Observations: typed numeric or text value, unit, observed timestamp, recorded timestamp, source, verification status, interpretation, notes and recorder.
- Pregnancy context: explicit `unknown`, `pregnant`, `not_pregnant`, or `not_applicable` state. The legacy boolean remains synchronized only when a definite state is known, preserving assessment-engine compatibility.
- Encounter association: conditions, allergies and observations may link to an encounter belonging to the same patient and organization.

### State semantics

- Allergy knowledge status remains distinct from individual allergy verification: `unknown`, `no_known_allergies`, or `known_allergies`.
- Individual clinical records distinguish `unconfirmed`, `confirmed`, and `refuted` verification.
- The UI defaults newly entered context to unconfirmed; it does not silently verify it.
- Marking the patient as having no known allergies is rejected while active, non-refuted allergy entries remain.
- Confirmed weight and eGFR observations synchronize the existing patient summary fields used by the assessment engine. All observations remain preserved as historical source records.
- Pregnancy observations update the compatibility boolean only when the observation is confirmed and has a definite positive/negative value.

### API

- `GET /patients/{patient_id}/clinical-context`
- `POST /patients/{patient_id}/conditions`
- `PATCH /patients/{patient_id}/conditions/{condition_id}`
- `POST /patients/{patient_id}/allergies`
- `PATCH /patients/{patient_id}/allergies/{allergy_id}`
- `POST /patients/{patient_id}/observations`
- Existing `PATCH /patients/{patient_id}` updates the allergy knowledge and pregnancy status fields with validation.

Observations are append-only through this API; corrections should be recorded as a new observation rather than rewriting the original clinical measurement.

## Phase 3.5 — Clinical History & Encounter Management

### Encounter records

- Encounter types: outpatient, inpatient, emergency, telehealth, pharmacy review, medication review and other.
- Start/end timestamps, clinician association, lifecycle status, reason, summary, recorder and recorded timestamp.
- End time cannot precede start time.
- A clinician assigned to an encounter must be an active member of the patient's organization.
- Encounter records are updated through controlled status/summary changes and are not hard-deleted.

### Timeline

`GET /patients/{patient_id}/timeline` returns a chronological feed containing:

- Encounters.
- Diagnoses/conditions.
- Allergies.
- Clinical observations.
- Medication records (including their current recorded status and source).
- Historical medication safety assessments.

Each event includes its type, event timestamp, title, description where available, source and relevant status/verification metadata. Timeline sorting normalizes timestamps to UTC to avoid lexical-order errors across timezone offsets.

### API

- `POST /patients/{patient_id}/encounters`
- `GET /patients/{patient_id}/encounters`
- `PATCH /patients/{patient_id}/encounters/{encounter_id}`
- `GET /patients/{patient_id}/timeline`

## Security and integrity

- Every endpoint requires the existing permission dependency and patient-level access check.
- Read operations require patient read access; mutations require patient write access.
- Archived patient records are read-only until restored.
- Queries constrain child records by patient and organization.
- Encounter references are validated against the same patient and organization.
- RLS identity/organization/permission context is bound before patient access and data operations.
- Audit events are staged in the same transaction as each clinical mutation.
- No clinical context or encounter hard-delete endpoint is exposed.

## Database migration

Migration `0007_clinical_context_history` follows `0006_patient_identity` and adds:

- Patient pregnancy knowledge state and a check constraint.
- Condition resolution timestamp, notes and encounter association.
- Allergy onset timestamp, notes and encounter association.
- Observation interpretation, verification status, notes and encounter association.
- Encounter status, reason, summary, recorder and recorded timestamp, with a status check and patient/time index.

Existing patient, condition, allergy, observation and encounter records are retained. Defaults make the new state fields explicit for existing rows.

## Frontend integration

- Patient detail now includes a live Clinical Context manager backed by the new APIs.
- Clinicians can add diagnoses, allergies and observations; newly entered records are unconfirmed by default.
- Verification selectors allow condition/allergy confirmation or refutation.
- Allergy knowledge state can be set explicitly, subject to backend consistency validation.
- Observation entry supports weight, eGFR, serum creatinine, blood pressure, heart rate, temperature, height, BMI, pregnancy status and other numeric/text context.
- Clinical Timeline reads the server-generated longitudinal feed and supports recording encounters.
- Query caches refresh patient profile, clinical context and timeline after mutations.
- Archived patient views are read-only.

## Verification performed in this build environment

- Python compilation: passed.
- SQLAlchemy mapper configuration: passed.
- SQLite schema creation: passed (34 mapped tables).
- Focused ORM and migration tests: 8 passed.
- Combined patient API/workspace, ORM and migration tests: 13 passed using a temporary in-process `jellyfish` import shim because the dependency is missing from this runtime. The shim was not added to the repository and does not validate phonetic matching behaviour.
- FastAPI clinical route registration: 9 expected routes verified.
- Alembic SQLite upgrade, downgrade/re-upgrade and metadata drift checks: passed in the focused migration test suite.
- PostgreSQL offline migration SQL generation through revision `0007_clinical_context_history`: passed.

Not verified in this environment:

- Frontend typecheck or production build; `npm ci` did not complete within the available runtime window.
- Live PostgreSQL/Supabase migration or RLS integration.
- Browser-based end-to-end workflows.
- Full test suite with the actual installed `jellyfish` dependency.

## Deployment note

Do not deploy the updated application against a database still at revision `0006_patient_identity`. Back up the database, review migration `0007_clinical_context_history.py`, apply it through the normal controlled migration process, and verify `alembic current` reports `0007_clinical_context_history` before deploying the matching application code. Never share database credentials or secret keys in chat.

## Clinical safety boundary

These records are structured clinical documentation, not autonomous diagnoses. Unknown and unconfirmed states remain visible. This phase does not introduce new clinical decision rules or claim that absence of recorded context means absence of disease, allergy, pregnancy or risk.
