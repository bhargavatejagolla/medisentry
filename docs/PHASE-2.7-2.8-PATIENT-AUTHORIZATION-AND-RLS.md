# MediSentry — Phase 2.7 & 2.8

## Patient-level authorization and PostgreSQL Row Level Security

**Status:** Application-level implementation and migration created. SQLite negative tests and PostgreSQL migration SQL generation verified. Live Supabase/PostgreSQL policy execution remains a deployment verification step.

## Security model

MediSentry now applies authorization in two independent places:

1. **FastAPI authorization:** each patient-facing route checks the authenticated user, active organization membership, RBAC permission, patient organization and patient-level assignment/grant.
2. **PostgreSQL RLS:** policies repeat the patient/organization boundary inside the database. The frontend's selected organization is only a request hint; it is never trusted without checking membership and patient access on the server.

The authenticated subject is taken from the verified Supabase JWT. `X-Organization-ID` is validated against an active membership. FastAPI then sets transaction-local values (`app.user_id`, `app.organization_id`, `app.permission`) using PostgreSQL `set_config(..., true)`. Transaction-local settings do not persist on pooled connections after commit/rollback.

## Patient access semantics

Every patient request requires an active organization membership **and** one of:

- An active `patient_access` grant for the same user and patient, with a valid start/expiry window and no revocation.
- An active `patient_care_teams` assignment for the same user and patient.

Access levels:

| Level | Meaning |
|---|---|
| `read` | Read patient data and inherited assessments/alerts. |
| `write` | Read and perform permitted clinical writes/assessments. |
| `manage` | Manage patient access grants and care-team assignments. |

Care-team roles `clinician`, `attending_clinician`, `pharmacist` and `care_manager` grant read/write. Other active care-team roles, including `reviewer`, grant read only. Alert review is separately gated by the RBAC `alert.review` permission, so a reviewer with read access can review alerts without receiving permission to alter patient medication records.

Organization membership alone does not grant access to every patient. Organization administrators also need an explicit patient assignment/grant to view clinical data. This is deliberate least-privilege behavior.

When a clinician creates a patient, the creator is explicitly assigned a `manage` grant and clinician care-team entry in the same transaction. Patient access grants can be granted/revoked through:

- `POST /patients/{patient_id}/access`
- `DELETE /patients/{patient_id}/access/{user_id}`

Granting/revoking requires `patient.update`, existing `manage` access to that patient, and an active target membership in the same organization. Changes produce `audit_events` records. Revocation is a status change, not a destructive delete.

Unauthorized and nonexistent patient identifiers return the same `404 Patient not found` response to reduce patient enumeration.

## Inherited access

- Patient medications, identifiers, conditions, allergies, observations, encounters, consents, medication sources, reconciliation sessions, orders and administrations are scoped through `patient_id`.
- Assessments are scoped through `assessments.patient_id`.
- Alerts, assessment snapshots and clinical evidence inherit access through their assessment.
- Reconciliation items inherit access through their reconciliation session.
- Medication changes inherit access through the patient medication.
- Alert reviews inherit access through the alert and assessment.
- Dashboard counts, activity, recent patients, alert queues and unresolved medication queues are filtered to accessible patient IDs at the service query level as well as by RLS.

Assessment records, snapshots, evidence, alert reviews, medication changes and audit events are treated as historical records. RLS intentionally provides no general DELETE policy for clinical data. Alert review updates are permitted only with `alert.review` and read access to the linked patient; reviewer decisions are also appended to `alert_reviews` and `audit_events`.

## PostgreSQL RLS migration

Migration: `backend/migrations/versions/0004_patient_access_rls.py`

Revision: `0004_patient_access_rls`
Parent: `0003_rbac_catalogue`

The migration creates fixed-search-path authorization helper functions and enables + forces RLS across identity, organization, patient, medication, reconciliation, assessment, alert, evidence and audit tables. It creates SELECT/INSERT/UPDATE/DELETE policies only where the operation is required. Unspecified operations are denied by PostgreSQL's default-deny RLS behavior (subject to SQL table grants).

The four medication catalogue tables are non-PHI reference data: authenticated application identities may read them; application writes are not policy-enabled.

SQLite migrations intentionally skip PostgreSQL-specific RLS DDL. SQLite tests verify FastAPI query scoping and negative authorization behavior, not PostgreSQL policy execution.

## CRITICAL: runtime database role

**Do not run FastAPI with the Supabase `postgres`/superuser connection.** PostgreSQL superusers and roles with `BYPASSRLS` bypass RLS even when `FORCE ROW LEVEL SECURITY` is enabled. The database role that FastAPI uses must be a dedicated non-superuser, non-table-owner, non-`BYPASSRLS` role.

Use two connection URLs:

- `DATABASE_URL`: restricted runtime role used by FastAPI.
- `MIGRATION_DATABASE_URL`: trusted schema-owner/migration connection used only by Alembic and controlled migration scripts.

Example SQL to run as a database administrator in the Supabase SQL editor (replace the password locally; never commit it):

```sql
CREATE ROLE medisentry_app
  LOGIN PASSWORD 'REPLACE_WITH_A_LONG_RANDOM_PASSWORD'
  NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS;

GRANT CONNECT ON DATABASE postgres TO medisentry_app;
GRANT USAGE ON SCHEMA public TO medisentry_app;
GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA public TO medisentry_app;
GRANT DELETE ON public.membership_roles TO medisentry_app;
GRANT UPDATE (display_name, avatar_path) ON public.profiles TO medisentry_app;

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE ON TABLES TO medisentry_app;
```

If your migration objects are owned by a role other than `postgres`, adjust `ALTER DEFAULT PRIVILEGES` to that owner. Do not grant broad DELETE privileges to the runtime role. Confirm the actual pooler/direct connection username format in your Supabase project's **Connect** panel; do not guess it.

Verify the actual runtime connection:

```sql
SELECT current_user, r.rolsuper, r.rolbypassrls,
       pg_get_userbyid(c.relowner) AS patients_table_owner,
       (pg_get_userbyid(c.relowner) = current_user) AS is_table_owner
FROM pg_roles r
CROSS JOIN pg_class c
WHERE r.rolname = current_user
  AND c.oid = 'public.patients'::regclass;
```

Required result: `rolsuper = false`, `rolbypassrls = false`, `is_table_owner = false`.

Set the two URLs in `backend/.env`:

```dotenv
DATABASE_URL=postgresql+psycopg://<runtime-role-connection>
MIGRATION_DATABASE_URL=postgresql+psycopg://<migration-owner-connection>
```

Do not paste either URL into chat or commit `.env`.

## Apply migrations

Back up the database first. Apply with the migration-owner URL:

```powershell
cd backend
uv sync --all-groups
uv run alembic upgrade head
uv run alembic current
uv run alembic check
```

The existing Sydney Supabase project has not been changed by this source implementation. Apply only after reviewing the migration SQL and verifying the runtime role.

## Tests and verification

Local tests:

```powershell
cd backend
uv run pytest -q tests/unit/test_patient_access.py tests/unit/test_authorization.py tests/unit/test_db_models.py tests/migrations/test_alembic_migrations.py
```

Live PostgreSQL RLS tests are provided in `tests/integration/test_postgres_rls.py`. Configure two environment variables locally:

- `RLS_TEST_ADMIN_DATABASE_URL`: migration/admin connection used only to seed and clean isolated test records.
- `RLS_TEST_APP_DATABASE_URL`: restricted `medisentry_app` connection used to exercise policies.

Then run:

```powershell
uv run pytest -q tests/integration/test_postgres_rls.py
```

The live test checks that the runtime role is not superuser, not `BYPASSRLS`, and not the patients table owner; anonymous/no-context reads return no patient; organization membership alone does not reveal a patient; cross-organization records remain invisible; an explicit read grant enables SELECT; and a read-only grant cannot UPDATE a patient.

## Verification performed during implementation

- Python compilation: passed.
- Focused ORM, migration, RBAC and patient authorization tests: **18 passed**.
- Clean SQLite migration upgrade/downgrade tests: passed; PostgreSQL-only RLS DDL is intentionally skipped on SQLite.
- PostgreSQL offline migration SQL generation: passed.
- Generated PostgreSQL migration contains **75 CREATE POLICY statements** and **33 FORCE ROW LEVEL SECURITY statements**.
- Full backend test collection remains blocked in this environment because `jellyfish` is not installed (`ModuleNotFoundError`).
- Live PostgreSQL/Supabase migration and authenticated-user RLS tests have **not** been run here; the optional integration test is skipped unless both connection URLs are configured.
- Frontend build/typecheck was not run.

## Operational cautions

1. A custom GUC is a transaction context mechanism, not a substitute for protecting the database credential. Never expose the runtime database URL to the browser.
2. RLS is defense in depth. FastAPI must continue to verify JWTs, organization membership, RBAC permission and patient-level access.
3. Do not use Supabase service-role credentials in the browser.
4. Do not use real patient data until the live PostgreSQL RLS test passes with the restricted runtime role and the remaining Phase 2.7/2.8 deployment checks are complete.
5. Any new patient-linked table must be added to the RLS migration and covered by an authorization test before an API endpoint uses it.
