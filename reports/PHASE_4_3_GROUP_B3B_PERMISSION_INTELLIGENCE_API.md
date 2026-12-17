# Phase 4.3 Group B3B — Permission Intelligence API

**Status**: Implemented & verified (read-only API; no live role grants modified; no commits/pushes, per task scope).

---

## 1. Architecture & Runtime Source of Truth

- **Runtime Authority**: `load_authorization_context()` (`backend/app/authorization/permissions.py:61–96`) reads effective permissions exclusively from PostgreSQL (`organization_memberships -> roles -> role_permissions -> permissions`).
- **Scope Clarification**: `OrganizationMembershipRow` is organization-scoped, whereas `RolePermissionRow` grants are global per `RoleRow` template (`scope: "global_role_template"`, `source_of_truth: "postgresql"`).
- **`ROLE_PERMISSIONS` Isolation**: `ROLE_PERMISSIONS` in `backend/app/authorization/catalogue.py` is **never** consulted by `list_role_catalogue()` or `get_role_permissions_detail()`. Only descriptive metadata (`PERMISSION_METADATA`, `ROLE_CATALOGUE_META`) is read from `catalogue.py`.

---

## 2. Endpoints Created / Updated

1. **`GET /roles/catalogue`** (`backend/app/api/roles.py`, `role_service.py:list_role_catalogue`)
   - Requires `membership.read` and binds `bind_rls_context(db, context, "membership.read")`.
   - Default (`include_reserved=false`): returns all 6 assignable roles (`clinician`, `pharmacist`, `reviewer`, `intake_staff`, `governance_reviewer`, `auditor`) with enriched metadata (`key`, `name`, `description`, `category`, `audience`, `assignable`, `reserved`).
   - With `?include_reserved=true`: also includes `organization_administrator` and `patient`; includes `platform_administrator` **only** if `"platform.manage" in context.permissions`.

2. **`GET /roles/catalogue/{role_key}/permissions`** (`backend/app/api/roles.py`, `role_service.py:get_role_permissions_detail`)
   - Read-only endpoint requiring `membership.read` + `bind_rls_context(db, context, "membership.read")`.
   - Rejects `platform_administrator` with `403` unless `"platform.manage" in context.permissions`.
   - Returns `404` for unknown `role_key`.
   - Executes batched queries (no N+1) against `RoleRow`, `PermissionRow`, and `RolePermissionRow` and returns `{ role, permissions, summary, source_of_truth: "postgresql", scope: "global_role_template" }` without exposing internal DB UUIDs, user IDs, or PHI.
   - Any live DB permission absent from `PERMISSION_METADATA` remains visible with `classified: false`, `category: "Unclassified"`, `risk_level: "medium"`, `protected: true`.

---

## 3. Canonical Metadata Coverage (24 Permissions + 9 Roles)

- `PERMISSION_METADATA` (`backend/app/authorization/catalogue.py`): Covers all **24** live PostgreSQL permissions across 9 categories (`Patient access`, `Document management`, `Clinical assessment`, `Alerts and escalation`, `Prescription workflow`, `Medication management`, `Membership and administration`, `Audit and governance`, `Platform administration`) with `risk_level` (`critical`, `high`, `medium`, `low`), `protected`, `intended_action`, and `api_areas`.
- `ROLE_CATALOGUE_META`: Covers all **9** installed roles (`patient`, `clinician`, `pharmacist`, `reviewer`, `intake_staff`, `governance_reviewer`, `auditor`, `organization_administrator`, `platform_administrator`) with `category`, `audience`, `assignable`, and `reserved`.

---

## 4. Frontend Typed API Client

- Created `frontend/lib/api/permission-intelligence-api.ts` using `apiRequest` from `../api` (`ApiError` handles `401`/`403`/`404`/`500`) and Zod schemas (`RoleCatalogueItemSchema`, `RolePermissionsDetailSchema`, `PermissionIntelligenceItemSchema`, `PermissionIntelligenceSummarySchema`).
- Contains zero hardcoded permission arrays or mock fallbacks.

---

## 5. Verification Results

- **Backend `mypy app`**: `Success: no issues found in 188 source files`.
- **Backend `pytest`** (`test_phase4_3_group_b3b_permission_intelligence.py`, `test_phase4_3_group_b3a_r_remediation.py`, `test_phase4_3_group_b2_directory_privacy.py`, `test_phase4_1_organization_overview.py`, `test_phase4_2_staff_and_access_requests.py`, `test_phase10_6_three_role_rbac.py`, `test_phase10_10_unified_onboarding.py`): **`10 passed`** in `32.98s`, including:
  - All 9 roles, `403` for `platform_administrator` without `platform.manage`, `200` with `platform.manage`.
  - Unknown role `404`, missing permission `403`, unauthenticated rejection, cross-org `403`, empty registry, unclassified DB permission visibility, and live DB `RolePermissionRow` add/remove reflection.
  - Live Supabase PostgreSQL `NOBYPASSRLS` verification (`test_phase4_3_group_b3b_live_postgresql_rls_inspection` confirming 9 roles and 24 permissions under `SET LOCAL ROLE` + `bind_rls_context`).

---

## 6. Recommendations for B4 (Permission Inspector UI)

1. Use `permissionIntelligenceApi.listCatalogue(true)` and `permissionIntelligenceApi.getRolePermissions(roleKey)` inside `/settings` to render category-grouped permissions, search, protected badges, and side-by-side role comparison.
2. Explicitly display `scope: "global_role_template"` so administrators understand that role templates are platform-defined while member assignments are organization-scoped.
3. Pending D1–D5 policy decisions from B3A-S remain untouched until Group B5.
