# Phase 4.3 Group B2 — Directory Privacy & Organization Isolation

**Baseline Commit**: `131ff04` (`origin/main`)  
**Status**: Implemented & verified (not committed/pushed, per task scope).

---

## 1. Original Vulnerability & Root Cause

- **Location**: `backend/app/api/roles.py` (`GET /roles/directory`, formerly `list_all_registered_logins`).
- **Root Cause**:
  1. Executed an unfiltered global `select(ProfileRow).order_by(ProfileRow.display_name, ProfileRow.email)` across all users on the platform.
  2. Did not call `bind_rls_context(db, context, "membership.role.assign")`.
  3. Any user with `membership.role.assign` in Organization A could enumerate `user_id`, `email`, `display_name`, and `status` of every registered user across Organization B and unaffiliated standalone accounts.

---

## 2. Files Changed

| File | Change |
| --- | --- |
| `backend/app/api/roles.py` | Secured `GET /roles/directory` (`list_organization_directory`, with backward-compatible `list_all_registered_logins` alias): added `bind_rls_context`, organization-scoped `EXISTS` filters, `q` search + `limit`/`offset` pagination, and verified-only `PatientUserLinkRow` projection. |
| `backend/tests/integration/test_phase4_3_group_b2_directory_privacy.py` | Added cross-tenant HTTP isolation + email onboarding tests and a live Supabase PostgreSQL `NOBYPASSRLS` RLS isolation test. |
| `reports/PHASE_4_3_GROUP_B2_DIRECTORY_PRIVACY.md` | This security & verification report. |

---

## 3. Visibility Rules, Authorization & RLS Behavior

- **Endpoint Authorization**: Requires `membership.role.assign` and a valid `X-Organization-ID` header (`400` if missing, `403` if caller lacks permission or belongs to another organization), and binds PostgreSQL transaction RLS variables via `bind_rls_context(db, context, "membership.role.assign")`.
- **Directory Visibility Rules** (`context.organization_id` only):
  1. **Memberships**: Included when `OrganizationMembershipRow.organization_id == org_id` and `status != "revoked"` (active, suspended, or invited). Revoked-only memberships are excluded.
  2. **Access Requests**: Included only when `OrganizationAccessRequestRow.organization_id == org_id` and `status == "pending"`. Historical rejected/approved requests without active membership/link are not surfaced.
  3. **Patient Links**: Included only when `PatientUserLinkRow.organization_id == org_id`, `verification_status == "verified"`, and `revoked_at IS NULL`. Pending/unverified or revoked patient links are excluded.
- **Email-Based Onboarding Preserved**: `POST /roles/members` (`onboard_member_by_email`) continues to resolve an exact normalized email without requiring the user to appear in `GET /roles/directory` beforehand, keeping onboarding capability separate from directory visibility.

---

## 4. Verification Results

- **Backend `mypy app`**: `Success: no issues found in 188 source files`.
- **Backend `pytest`** (`test_phase4_3_group_b2_directory_privacy.py`, `test_phase4_1_organization_overview.py`, `test_phase4_2_staff_and_access_requests.py`, `test_phase10_10_unified_onboarding.py`): **`5 passed`** in `30.72s`, including:
  - `test_phase4_3_group_b2_directory_org_isolation_and_onboarding`: Verified Org A cannot see Org B-only users, revoked Org A users, pending patient links, or unaffiliated users; verified search `q=Beta` returns `[]`; verified `POST /roles/members` email onboarding, role replacement, and revocation still succeed; verified `403` / `400` rejections.
  - `test_phase4_3_group_b2_live_postgresql_rls_directory_isolation`: Executed against live Supabase PostgreSQL using an ephemeral `NOLOGIN NOBYPASSRLS` role (`SET LOCAL ROLE`), confirming `rolsuper=False`, `rolbypassrls=False`, and that `organization_memberships`, `organization_access_requests`, and `profiles` queries return only Org A's authorized rows even without SQL `WHERE organization_id = ...` clauses.
- **Frontend**: No frontend files were modified in Group B2.

---

## 5. Remaining Security Limitations

1. **`profiles` RLS Policy (`0004_patient_access_rls.py`)**: Currently `profiles_self_select` restricts `SELECT` on `public.profiles` to `id = current_user_id()`. If the production backend connects with a non-owner `NOBYPASSRLS` database role, `GET /roles/directory` would only see the caller's own `ProfileRow` unless an organization-scoped `SELECT` policy is added to `public.profiles` for `membership.role.assign`.
2. **Exact-Email Probe on `POST /roles/members`**: `onboard_member_by_email` returns `404` if no active `ProfileRow` exists for the submitted email, which is standard for email-based invitation/onboarding but should remain restricted to `membership.role.assign` (and rate-limited at the gateway in production).
