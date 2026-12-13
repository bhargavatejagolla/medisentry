# MediSentry — Phase 3.6–3.7 Medication Management & Provenance

## Scope

This implementation adds patient-scoped medication CRUD and longitudinal medication provenance to the existing Phase 2/Phase 3 patient workspace. It builds on the existing `PatientMedicationRow`, `MedicationSourceRow`, `MedicationChangeRow`, authorization dependencies, RLS context binding and audit-event service.

## Backend

- `GET /patients/{patient_id}/medications`: list medication statements; supports status filtering and optional historical inclusion.
- `POST /patients/{patient_id}/medications`: create a medication statement and provenance source record in one transaction.
- `PATCH /patients/{patient_id}/medications/{medication_id}`: update permitted fields and append a before/after change record.
- `POST /patients/{patient_id}/medications/{medication_id}/discontinue`: discontinue with a required reason; no destructive delete endpoint exists.
- `GET /patients/{patient_id}/medications/{medication_id}/history`: return effective and recorded timestamps with before/after states.

All routes require organization permission and patient-level access. Write routes reject archived patients. Prescribers must be active members of the current organization. Patient identifiers are scoped by patient ID and authorization is checked before querying medication data. PostgreSQL RLS context is bound for each request.

## Lifecycle and provenance

- Supported states: `active`, `discontinued`, `on_hold`, `unknown`, `historical`.
- Record kind: `prescribed`, `reported`, `administered`, `unknown`.
- Verification: `unknown`, `unconfirmed`, `verified`, `rejected`.
- Records include start/end dates, effective timestamp, prescriber, recording clinician, discontinuation timestamp/reason and source metadata.
- `MedicationChangeRow` captures the previous and new state, actor, effective time and recorded time.
- Existing `verified` boolean and `source` field remain for compatibility with the existing assessment engine; richer status and kind fields supplement them.
- Status changes are validated. Discontinuation is a state transition, not deletion.

## Frontend

`PatientMedicationManager` is connected to the new patient-scoped API. It supports adding reported/prescribed/administered statements, status changes, discontinuation with reason and viewing medication change history. Query invalidation refreshes the medication list and patient profile after writes. Archived patients are read-only.

## Database

Alembic migration `0008_medication_lifecycle` follows `0007_clinical_context_history`. It adds lifecycle/provenance fields, foreign keys to profiles, validation constraints and a patient/date index. Existing medication rows receive safe defaults (`reported`, `unknown` verification) rather than being promoted to verified.

## Verification performed in this build environment

- Python compilation: passed.
- SQLAlchemy mapper configuration: passed; metadata contains 34 tables.
- Focused ORM and migration tests: 11 passed.
- SQLite migration upgrade/downgrade/re-upgrade/drift tests: included in the passing migration test run.

## Not verified here

- Full API integration suite could not be collected because `jellyfish` is missing from this runtime; the dependency is already declared by the project.
- Frontend typecheck/build was not run because `frontend/node_modules` is absent.
- Live Supabase migration and PostgreSQL RLS integration were not run.
- PostgreSQL offline SQL generation was not claimed: the configured offline URL defaults to SQLite, and the existing earlier batch migrations require a live SQLite connection in offline mode.

## Deployment note

Back up and review the target database before applying migration `0008_medication_lifecycle`. After integrating the repository and installing the declared dependencies, run:

```bash
cd backend
alembic upgrade head
alembic current
```

Expected head: `0008_medication_lifecycle`.

Do not deploy the application code against a database that has not been migrated. Do not share `.env`, database passwords or Supabase secret keys.
