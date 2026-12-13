# MediSentry Phase 3.2–3.3 — Patient Registry & Clinical Workspace

## Scope

This implementation connects patient identity and registry operations to the patient detail workspace. It extends the Phase 2 ORM, authorization, RLS, audit and frontend foundations; it does not replace them.

## 3.2 Patient registration and identity

### Data model

`patients` now has optional `display_name`, `preferred_name` and `date_of_birth` fields. They are optional at the ORM level to preserve existing legacy and synthetic records; the authenticated registration API requires `display_name`. `archived_at` remains the lifecycle source of truth. Organization-specific identifiers continue to use `patient_identifiers` and its `(organization_id, identifier_type, identifier_value)` uniqueness constraint.

Migration: `0006_patient_identity` (after `0005_storage_audit`). It adds the three identity columns and two registry indexes. Existing patient rows are preserved; no fabricated names or dates are backfilled.

### Registration behavior

- Validates display name, optional DOB, optional age/weight/eGFR, identifier count and field lengths.
- Derives age from DOB when DOB is supplied, avoiding a stale manually entered age projection.
- Detects possible duplicates by normalized display name + exact DOB within the active organization. It returns HTTP 409 and a possible-match ID; it never merges records automatically.
- Normalizes organization-specific identifier values to uppercase and checks for existing assignments before insert. The database uniqueness constraint remains the final concurrency guard.
- Creates the patient, creator `care_lead` grant and care-team assignment in one transaction.
- Creates structured `patient_conditions` for initial diagnoses after the creator grant has been flushed, while retaining `diagnoses_json` as a compatibility projection for the current assessment adapter.
- Writes a patient creation audit event in the same transaction.

### Registry behavior

`GET /patients` supports `q`, `status=active|archived|all`, `limit` and `offset`. Search is organization-scoped and additionally filtered by explicit patient access. It searches display/preferred name, ID prefix and organization identifier. Active records are shown by default.

`PATCH /patients/{id}` updates supported patient identity/context summary fields. `POST /patients/{id}/archive` performs a soft archive; `POST /patients/{id}/restore` restores the record. Clinical rows are never physically deleted. Archive/restore and profile updates are audited. Archived patients are excluded from the active registry and from new medication safety assessments.

## 3.3 Patient profile and clinical workspace

`GET /patients/{id}` now returns a connected patient profile aggregate:

- Identity, lifecycle, organization-scoped identifiers and creator.
- Demographic and current clinical summary fields.
- Medication statements, including unresolved/ambiguous identity state.
- Structured conditions and allergy records.
- Allergy knowledge state (`unknown`, `no_known_allergies`, `known_allergies`).
- Recent clinical observations.
- Encounter and assessment activity.
- Clinical summary counts and the five most recent assessment summaries.

The frontend registry now includes patient registration, search, active/archived filters, patient identifiers, and links to the patient profile. The profile displays identity, lifecycle status, clinical summary metrics, conditions, allergy knowledge, observations, medication summary, documents and assessment history. Archive and restore actions are connected to the API.

## Security and transaction notes

- All authenticated patient endpoints retain the existing permission dependency and active organization context.
- Patient reads are constrained by organization and explicit patient access; no organization-wide implicit access is introduced.
- Creator access is established before child clinical rows are flushed, so PostgreSQL RLS can evaluate the patient grant.
- Audit events are staged in the same transaction as the mutation.
- RLS context is rebound after commits before subsequent reads because transaction-local PostgreSQL settings do not survive commit.
- Patient archive is a soft lifecycle transition. Existing history and document references remain intact.
- Duplicate detection is a warning/guard, not a definitive identity match. It must not be used to merge records.

## API contract summary

| Method | Route | Purpose |
|---|---|---|
| GET | `/patients?q=&status=&limit=&offset=` | Search/list authorized patients |
| POST | `/patients` | Register patient and initial diagnoses/medications |
| GET | `/patients/{patient_id}` | Retrieve patient workspace aggregate |
| PATCH | `/patients/{patient_id}` | Update supported profile fields |
| POST | `/patients/{patient_id}/archive` | Soft archive with reason |
| POST | `/patients/{patient_id}/restore` | Restore archived record |
| POST/DELETE | `/patients/{patient_id}/access...` | Existing explicit patient access workflow |

## Verification

- Python compile: passed.
- ORM, authorization, patient access, audit/storage and migration test selection: 29 passed.
- New patient workspace service tests: 3 passed using an in-memory SQLite database and a temporary in-process `jellyfish.metaphone` shim because `jellyfish` is not installed in this isolated build runtime. The shim was not added to the repository.
- Existing full test collection remains blocked in this runtime by missing `jellyfish`; install the declared dependency from `backend/pyproject.toml` in the project environment and rerun the complete suite.
- Live Supabase migration, PostgreSQL RLS integration, frontend `npm run typecheck`, production build and browser E2E were not run here. The migration must be applied to the target database by the project owner after reviewing the migration and backing up the database.

## Deliberately deferred

- Full medication CRUD, medication start/end provenance and medication source lifecycle: Phase 3.6–3.7.
- Full encounter/diagnosis/allergy/observation editing screens: subsequent Phase 3 subphases.
- Reconciliation workflow: Phase 3.8–3.9.
- Clinical safety evaluation changes: Phase 5.
- This phase does not claim clinical validation or that an incomplete medication list is safe.
