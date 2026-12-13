# Phase 3.10–3.12 — Patient Workspace, Security & Acceptance

## Scope

This batch closes the Phase 3 patient workspace by connecting the existing patient registry, profile, clinical context, encounters, medication lifecycle, reconciliation, documents and assessment history to the authenticated API. It does not introduce a parallel demo data layer or a new database schema.

## 3.10 — Patient Workspace Frontend

### Existing connected workflows retained

- Patient registry reads from `GET /patients`, with organization-scoped search and active/archived filters.
- Registration posts to `POST /patients` and navigates to the newly created patient profile.
- Patient detail reads from `GET /patients/{patient_id}` and the assessment history endpoint.
- Clinical context, encounter timeline, medication CRUD/history, reconciliation sessions and patient documents use their dedicated API endpoints through the shared authenticated API client.
- Query invalidation refreshes the patient detail, registry and related clinical data after mutations.

### Improvements in this batch

- Added demographic profile editing for registered name, preferred name and date of birth. It uses the existing authenticated `PATCH /patients/{patient_id}` contract and invalidates profile and registry queries after success.
- Added debounced patient search to avoid issuing a request on every keystroke while retaining the current filter state.
- Added in-page navigation to the clinical context, medication, reconciliation, timeline, documents and assessment sections.
- Made document upload controls read-only for archived patient records while preserving authorized document viewing.
- Added visible status messaging for registry result refreshes.

### Interaction states

The existing components expose loading, empty, validation and mutation error states. Mutation buttons are disabled while requests are pending; server validation and authorization errors are surfaced through the shared toast/error components. The API client attaches the Supabase access token and active organization identifier to every API request and refreshes an expired session once after a 401 response.

## 3.11 — Security, Audit & Clinical Data Integrity

### Security controls reviewed

- Patient APIs require role permission and patient-level access; patient access requires active organization membership plus an explicit patient grant or qualifying care-team assignment.
- Clinical write paths bind the caller identity, organization and permission into the PostgreSQL transaction before patient-scoped operations.
- Medication and reconciliation mutations retain their transaction-scoped authorization checks and append audit/history records with their clinical changes.
- Document upload uses `document.upload`; listing and download use `document.read`; the storage bucket remains private and signed download URLs remain short-lived.
- Cross-patient medication links and cross-patient/organization encounter links are validated by the existing API contracts.
- Clinical records are not hard-deleted through the patient workspace. Archived patients are read-only for clinical mutations.

### Security fix in this batch

The document storage service previously called patient access checks without first binding the request's RLS context. This batch now binds `document.upload` or `document.read` before patient-scoped document queries. Uploads also explicitly reject archived patients at the service layer, in addition to hiding the upload control in the archived profile UI. A regression test verifies that RLS context is bound before access evaluation and that an archived patient is rejected before the storage provider is called.

### Audit and transaction expectations

- Clinical mutation and audit/history writes should remain in the same database transaction.
- Storage upload is a two-system operation: if metadata/audit persistence fails after object upload, the service attempts object cleanup; orphan cleanup remains a maintenance concern if provider cleanup itself fails.
- Audit events are append-only under the existing database controls.
- UI-level read-only controls are convenience only; backend authorization remains authoritative.

## 3.12 — Integration, Testing & Phase Acceptance

### Tests executed in this build environment

Commands:

```bash
cd backend
python -m compileall -q app tests
python -m pytest -q tests/unit/test_audit_storage_security.py tests/migrations/test_alembic_migrations.py
python -m pytest -q tests/unit/test_auth.py tests/unit/test_authorization.py tests/unit/test_orm_foundation.py tests/unit/test_clinical_orm_integration.py tests/unit/test_patient_access.py
alembic heads
```

Results:

- Focused storage/audit/migration regression tests: **8 passed**.
- Authentication, authorization, ORM and patient-access tests: **27 passed**.
- Python compilation: passed.
- Alembic reports one head: `0009_reconciliation_workflow`.

### Verification not completed here

- Full backend suite: collection is blocked because `jellyfish` is not installed in this runtime (`ModuleNotFoundError`). It is a declared project dependency; no substitute was added to the repository.
- Frontend typecheck and production build: not run because `npm ci` did not complete in this environment. No claim is made that the frontend build passed.
- Playwright browser tests: not run.
- PostgreSQL RLS integration test: requires `RLS_TEST_ADMIN_DATABASE_URL` and `RLS_TEST_APP_DATABASE_URL`; no live database credentials were available.
- Live Supabase migration and two-user/two-organization verification: not run.

### Acceptance checklist for the actual development environment

- [ ] Install backend dependencies from the lock/declared project dependencies, including `jellyfish`.
- [ ] Run the full backend test suite without import shims.
- [ ] Install frontend dependencies with `npm ci`.
- [ ] Run `npm run typecheck` and `npm run build`.
- [ ] Run Playwright against a test environment with a dedicated authenticated test account and synthetic patient data.
- [ ] Configure both RLS test database URLs using a privileged migration/admin connection and a non-superuser, non-table-owner, `NOBYPASSRLS` application role; run `tests/integration/test_postgres_rls.py`.
- [ ] Verify two users across two organizations, including no-grant, read-only, write-grant, revoked-grant and cross-organization cases.
- [ ] Verify archived patient write rejection for profile, context, medication, reconciliation, encounter and document upload operations.
- [ ] Verify medication and reconciliation changes plus audit events roll back together on a forced database failure.
- [ ] Back up the live database before applying any pending migrations; the latest migration head in this repository remains `0009_reconciliation_workflow`.

## Phase 3 acceptance status

**Implementation status:** Patient workspace UI and security hardening are integrated into the existing application.

**Verification status:** Focused backend checks pass. Full acceptance remains **pending** until the frontend build, browser E2E, full backend suite and real PostgreSQL RLS tests pass in the user's configured development environment.

This is a hackathon/product prototype and is not clinically validated or approved for autonomous clinical decision-making. Qualified clinicians remain responsible for review and decisions.
