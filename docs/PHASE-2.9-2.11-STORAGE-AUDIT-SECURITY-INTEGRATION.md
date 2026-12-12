# MediSentry — Phase 2.9–2.11: Storage, Audit and Security Integration

## Scope

This implementation extends the existing Phase 2.5–2.8 authentication, RBAC, patient-level authorization and RLS architecture. It does not replace the clinical engine or the existing patient/assessment API contracts.

### Phase 2.9 — Private document storage

- Adds a `patient_documents` metadata table with organization/patient composite foreign-key integrity, uploader identity, object path, content type, byte size, SHA-256 digest and lifecycle status.
- Adds a private `patient-documents` Supabase Storage bucket with a 10 MiB provider-side file-size limit and PDF/JPEG/PNG MIME allowlist.
- The browser uploads through FastAPI. Direct authenticated browser INSERT into `storage.objects` is intentionally not granted: FastAPI first checks `document.upload`, active organization membership, patient-level write access, file size, declared MIME type, file signature and filename extension. The server-only Supabase secret key is used only after those checks.
- Object names are server-generated and scoped as `{organization_uuid}/{patient_uuid}/{document_uuid}_{safe_filename}`.
- Downloads are issued only after `document.read`, organization and patient access checks. Signed download URLs expire after 120 seconds by default.
- Supabase Storage SELECT policy independently checks `auth.uid()`, active organization membership, document permission and patient-level access. No direct object UPDATE/DELETE policies are created.
- Clinical source documents are retained; the current API does not expose hard deletion. A replacement should be uploaded as a new document/version and retention should follow an explicit records policy.

Supported endpoints:

- `POST /patients/{patient_id}/documents` — validated upload (`multipart/form-data`, field `file`).
- `GET /patients/{patient_id}/documents` — authorized document metadata list.
- `GET /patients/{patient_id}/documents/{document_id}/download` — short-lived signed download URL.

New permissions:

- `document.read`: organization administrator, clinician, reviewer.
- `document.upload`: organization administrator, clinician.

Organization roles do not imply patient access. The caller must still have patient-level access.

### Phase 2.10 — Audit logging

The existing `audit_events` table is now used consistently for:

- Login/logout events reported by the frontend to an authenticated FastAPI endpoint.
- Patient list/detail access.
- Assessment creation and assessment reads.
- Alert review actions.
- Patient access grants/revocations and role assignment/revocation (existing services).
- Document upload, metadata listing and signed-download URL issuance.

Events capture actor, organization, patient (when applicable), action, target type/id, outcome, timestamp, request ID, IP address, user agent and structured details. Clinical values, document bytes and credentials are deliberately excluded from audit details.

PostgreSQL migration adds immutable audit triggers for UPDATE, DELETE and TRUNCATE, removes mutation grants from PUBLIC/anon/authenticated, and keeps RLS read scope restricted to the active organization and authorized patient. Login/logout events can be recorded before an organization is selected, with a null organization/patient scope.

Authentication events are application-confirmed events emitted by the browser after login and before logout. They are not a substitute for authoritative Supabase Auth audit/webhook events: a closed browser or network failure can prevent a client event from reaching the API. Production deployment should additionally forward Supabase Auth event/webhook records into the audit pipeline.

Audit endpoint:

- `GET /audit/events` — requires `audit.read` and an active organization context.

### Phase 2.11 — Security integration

- Frontend login and logout now call the authenticated audit-event endpoint.
- Patient detail UI includes document listing, upload and download controls.
- API calls continue to carry the Supabase access token and active `X-Organization-ID` header.
- FastAPI authorization remains server-side; UI visibility is not an authorization boundary.
- RLS transaction context is bound by the existing authorization dependency. The runtime database role must not own protected tables and must not be superuser or have `BYPASSRLS`.
- Alembic uses the privileged `MIGRATION_DATABASE_URL`; FastAPI uses a separate least-privilege `DATABASE_URL`.

## Configuration

Backend `.env` must include:

```dotenv
SUPABASE_URL=https://YOUR_PROJECT_REF.supabase.co
SUPABASE_PUBLISHABLE_KEY=YOUR_SUPABASE_PUBLISHABLE_KEY
SUPABASE_SECRET_KEY=YOUR_SERVER_ONLY_SUPABASE_SECRET_KEY
STORAGE_PATIENT_DOCUMENTS_BUCKET=patient-documents
STORAGE_MAX_UPLOAD_BYTES=10485760
STORAGE_SIGNED_URL_SECONDS=120
DATABASE_URL=postgresql+psycopg://medisentry_app:...@.../postgres
MIGRATION_DATABASE_URL=postgresql+psycopg://migration_operator:...@.../postgres
```

`SUPABASE_SECRET_KEY` is server-only. Never put it in `frontend/.env.local`, browser bundles, source control, screenshots or chat. Do not use the Supabase `postgres` superuser connection as FastAPI's runtime connection.

Apply schema and Storage bucket/policies with the migration operator after backup:

```powershell
cd backend
uv sync --all-groups
uv run alembic upgrade head
uv run alembic current
uv run alembic check
```

Then verify the runtime role has `rolsuper=false`, `rolbypassrls=false`, and does not own protected tables. Use the separate migration connection only for Alembic/bootstrap operations.

## Verification performed in this implementation environment

- Focused security, ORM, patient-access, authorization and migration tests: **24 passed, 1 skipped**.
- Clean SQLite Alembic upgrade through `0005_storage_audit`: passed.
- Alembic metadata drift check after upgrade: **no new upgrade operations detected**.
- PostgreSQL Alembic offline SQL generation through the new migration: passed.
- Python compileall for backend application, migrations and tests: passed.

Not verified here:

- Live Supabase Storage upload/download, because no live Supabase secret key was supplied to this environment.
- Live PostgreSQL RLS/storage policy execution. The existing PostgreSQL integration test was skipped because `RLS_TEST_ADMIN_DATABASE_URL` and `RLS_TEST_APP_DATABASE_URL` were not configured.
- Full backend regression suite. Collection is blocked by the environment missing `jellyfish`; dependency is declared in `pyproject.toml`, but package installation could not reach the package index in this environment.
- Frontend typecheck/build and browser E2E, because `node_modules` is not installed and network installation is unavailable here.

## Production acceptance checklist

- [ ] Apply `0005_storage_audit` to a backed-up Supabase project using the migration connection.
- [ ] Configure a non-superuser, non-table-owner FastAPI runtime DB role without `BYPASSRLS`.
- [ ] Configure the server-only Supabase secret key in backend secret storage.
- [ ] Verify bucket is private and bucket MIME/size restrictions are visible in Supabase.
- [ ] Run live tests for two users, two organizations, patient grants, reviewer read-only behavior, revoked access, anonymous Storage access and cross-patient downloads.
- [ ] Verify audit UPDATE/DELETE/TRUNCATE fail under the runtime role.
- [ ] Run full backend clinical regression tests after `uv sync --all-groups`.
- [ ] Run frontend `npm ci`, `npm run typecheck`, `npm run build` and Playwright E2E.
- [ ] Test backup/restore and migration downgrade only in a disposable environment. Downgrade refuses to delete a non-empty patient-documents bucket.
- [ ] Keep real patient data out of the hackathon prototype until all live acceptance checks pass and clinical/privacy review is complete.

## Important limitations

This is a hackathon/prototype security foundation, not a claim of regulatory compliance or clinical production readiness. A signed URL is a bearer capability until expiry; do not log it, and keep expiry short. Application-issued signed downloads are audited when the URL is issued, not when the recipient actually retrieves each byte. Add a malware scanning/quarantine workflow, formal retention/legal-hold controls, authoritative Auth webhooks, operational alerting and independent security review before production use.
