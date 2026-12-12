# Phase 2.6 — Roles and Permissions

## Goal

Implement server-enforced, organization-scoped RBAC on top of the Supabase identity established in Phase 2.5. Supabase authenticates the person; MediSentry's PostgreSQL records decide what that person may do.

## Architecture

1. FastAPI validates the Supabase access token through the existing Phase 2.5 dependency.
2. Every permission check requires `X-Organization-ID`.
3. The authorization layer verifies an active application profile, active organization and active membership for the verified JWT subject.
4. Permissions are derived only from database joins across `organization_memberships -> membership_roles -> roles -> role_permissions -> permissions`.
5. The permission dependency denies by default with HTTP 403. A missing organization context returns HTTP 400.
6. Role assignment is performed only through the protected role-management endpoints. The organization administrator cannot grant or revoke administrator/platform roles.
7. Role assignment and revocation write `permission_change` audit events in the same database transaction.

JWT `user_metadata`, browser state, request-body role values and client-side route guards are never treated as authorization evidence.

## Built-in role-permission matrix

| Permission | Organization administrator | Clinician | Reviewer | Platform administrator |
|---|:---:|:---:|:---:|:---:|
| `patient.read` | ✓ | ✓ | ✓ | ✓ |
| `patient.create` | ✓ | ✓ | — | ✓ |
| `patient.update` | ✓ | ✓ | — | ✓ |
| `assessment.preview` | ✓ | ✓ | — | ✓ |
| `assessment.run` | ✓ | ✓ | — | ✓ |
| `assessment.read` | ✓ | ✓ | ✓ | ✓ |
| `alert.read` | ✓ | ✓ | ✓ | ✓ |
| `alert.review` | ✓ | — | ✓ | ✓ |
| `dashboard.read` | ✓ | ✓ | ✓ | ✓ |
| `membership.read` | ✓ | — | — | ✓ |
| `membership.role.assign` | ✓ | — | — | ✓ |
| `membership.manage` | ✓ | — | — | ✓ |
| `audit.read` | ✓ | — | ✓ | ✓ |
| `organization.manage` | ✓ | — | — | ✓ |
| `platform.manage` | — | — | — | ✓ |

The platform administrator role is reserved for a separately controlled operator provisioning process and is not assignable through the organization role API. The organization administrator role is also excluded from the regular role assignment API.

## Implemented API authorization

All routes below require a valid Supabase access token as well as the listed permission and active organization membership:

| Route | Required permission |
|---|---|
| `GET /patients` | `patient.read` |
| `POST /patients` | `patient.create` |
| `GET /patients/{patient_id}` | `patient.read` |
| `POST /assessments/preview` | `assessment.preview` |
| `POST /assessments/patients/{patient_id}` | `assessment.run` |
| `GET /assessments/patients/{patient_id}/history` | `assessment.read` |
| `GET /assessments/{assessment_id}` | `assessment.read` |
| `POST /alerts/{alert_id}/review` | `alert.review` |
| `GET /dashboard/summary` | `dashboard.read` |
| `GET /roles/catalogue` | `membership.read` |
| `POST /roles/members/{user_id}` | `membership.role.assign` |
| `DELETE /roles/members/{user_id}/{role_key}` | `membership.role.assign` |

`/health` remains a public liveness endpoint. `/auth/me` continues to require authentication but does not require organization membership.

## Database migration

`0003_rbac_catalogue` seeds the permission catalogue and built-in role templates with stable UUIDs. Built-in roles use the `system` scope as centrally managed templates; the role assignment is attached to a specific organization membership. The migration is reversible when no membership assignment still references the seeded role rows.

Apply it with:

```powershell
cd backend
uv run alembic upgrade head
uv run alembic current
uv run alembic check
```

## First organization administrator

There is deliberately no public HTTP endpoint to create an administrator. After the Supabase user has signed in at least once (so `/auth/me` provisions an active application profile), an operator can create the first organization and its administrator:

```powershell
$env:MEDISENTRY_ALLOW_ADMIN_BOOTSTRAP = "true"
uv run python scripts/bootstrap_organization_admin.py --user-id <SUPABASE_USER_UUID> --organization-name "MediSentry Demo Clinic" --organization-slug "medisentry-demo-clinic"
Remove-Item Env:MEDISENTRY_ALLOW_ADMIN_BOOTSTRAP
```

The command requires explicit environment confirmation, creates the organization and active membership if absent, refuses to reactivate a suspended/revoked membership, and grants the built-in organization administrator role. Never expose this script through a public endpoint or a browser action.

## Client integration

For every authenticated clinical API request, send:

```http
Authorization: Bearer <supabase_access_token>
X-Organization-ID: <active_organization_uuid>
```

The active organization ID is context, not proof of membership. The server verifies membership and permissions on every request. The frontend must hide unavailable actions for usability, but the backend remains the security boundary.

## Verification performed

- Authorization-context unit tests: active membership, wrong-organization denial and inactive-profile denial.
- Privilege-escalation test: organization administrators cannot assign administrator/platform roles through the API service.
- Audit test: role assignment writes a `permission_change` event.
- Existing ORM model tests.
- Alembic clean database upgrade, schema drift check and downgrade to legacy baseline.
- PostgreSQL offline upgrade and downgrade SQL generation.

Focused test command:

```powershell
cd backend
uv run pytest -q tests/unit/test_authorization.py tests/unit/test_db_models.py tests/migrations/test_alembic_migrations.py
```

## Security boundary and remaining work

This phase establishes role-based permission checks and active organization membership checks. It does **not** complete patient-level authorization or PostgreSQL RLS. Existing clinical service queries still need to be consistently constrained to the active organization and assigned patient access grants. That is the purpose of Phase 2.7 and Phase 2.8. Until those phases are implemented and tested, do not use real patient data or treat the application as production-ready.

The full backend suite and live Supabase/PostgreSQL integration were not verified in this build environment. Ruff is also unavailable here. The focused tests and offline PostgreSQL migration generation passed; no live migration was applied to the Supabase project.

## Frontend organization context

The authenticated frontend now calls `GET /auth/organizations` after profile provisioning, displays the user's active organizations in the profile area, remembers the selected organization locally, and sends the selected ID as `X-Organization-ID` on clinical API requests. This locally stored ID is only a workspace selector; it never grants access. FastAPI rechecks the signed-in user's active membership and permission for that organization on every protected request.

The frontend production build/typecheck was not run in this environment because `frontend/node_modules` is not installed. Run `npm install` followed by `npm run typecheck` and `npm run build` locally.
