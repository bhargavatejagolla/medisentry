# Phase 4.3 Group A — Role Catalogue & Privilege Boundary Audit

**Baseline Commit**: `131ff04` (`origin/main`)  
**Scope**: Read-only architecture, database, RBAC catalogue, and privacy audit of MediSentry's role and permission system prior to implementing Phase 4.3 Group B–D.

---

## 1. Sources & Live Database Inspected

| Artifact / Layer | Source Reference | Notes |
| --- | --- | --- |
| Canonical Python catalogue | `backend/app/authorization/catalogue.py` | Defines `PERMISSIONS` (21 keys) and `ROLE_PERMISSIONS` (5 roles) |
| Role management service | `backend/app/authorization/role_service.py` | Defines `ASSIGNABLE_ROLE_KEYS` (6 keys), `list_assignable_roles`, `onboard_member_by_email`, `update_membership_status`, `assign_role`, `revoke_role` |
| Role & directory API | `backend/app/api/roles.py` | `GET /roles/catalogue`, `GET /roles/directory`, `GET /roles/members`, `POST /roles/members`, `POST/DELETE /roles/members/{user_id}` |
| Membership ORM schema | `backend/app/db/models/identity.py` (`OrganizationMembershipRow`) | `UniqueConstraint("organization_id", "user_id", name="uq_org_membership_user")` |
| Role & permission migrations | `backend/migrations/versions/0003_roles_permissions_catalogue.py`, `0005_*`, `0028_granular_hospital_roles.py`, `0029_phase10_6_patient_links_and_rbac.py`, `0033_*`, `0034_*` | Seeded 9 roles and 24 permissions in PostgreSQL |
| Frontend settings UI | `frontend/app/settings/page.tsx` | `PRIMARY_STAFF_ROLE_KEYS = new Set(["clinician", "pharmacist"])` filters `/roles/catalogue` in the UI |
| Live PostgreSQL DB | Read-only SQLAlchemy inspection of `roles`, `permissions`, `role_permissions` | Verified exact installed rows against `catalogue.py` |

---

## 2. Role Catalogue Verification (`RoleRow` vs `ROLE_PERMISSIONS` vs `ASSIGNABLE_ROLE_KEYS` vs Frontend)

The live PostgreSQL database currently has **9 `RoleRow` records** and **24 `PermissionRow` records**, whereas `backend/app/authorization/catalogue.py` only defines **5 roles** in `ROLE_PERMISSIONS` and **21 permissions** in `PERMISSIONS` (missing the 3 `patient.own.*` permissions seeded by migration `0029`).

| Role Key | Installed in DB (`RoleRow`) | In `catalogue.py` `ROLE_PERMISSIONS` | In `ASSIGNABLE_ROLE_KEYS` | Shown in `/settings` UI | Classification | Current DB Permission Count & Notes |
| --- | --- | --- | --- | --- | --- | --- |
| `clinician` | Yes | Yes (14 perms) | Yes | Yes | **Assignable (Primary Staff)** | **15 perms in DB** (`+alert.review` vs `catalogue.py`) |
| `pharmacist` | Yes | Yes (13 perms) | Yes | Yes | **Assignable (Primary Staff)** | **12 perms in DB** (missing `document.read` vs `catalogue.py`) |
| `reviewer` | Yes | Yes (9 perms) | Yes | Hidden by `PRIMARY_STAFF_ROLE_KEYS` | **Assignable (Specialized Staff)** | **9 perms in DB**; matches `catalogue.py` |
| `auditor` | Yes (`0028`) | **No** | Yes | Hidden by `PRIMARY_STAFF_ROLE_KEYS` | **Assignable (Specialized Governance)** | **5 perms in DB**: `alert.read`, `assessment.read`, `audit.read`, `dashboard.read`, `patient.read` |
| `governance_reviewer` | Yes (`0028`) | **No** | Yes | Hidden by `PRIMARY_STAFF_ROLE_KEYS` | **Assignable (Specialized Governance)** | **6 perms in DB**: includes `organization.manage` (privilege leak!) |
| `intake_staff` | Yes (`0028`) | **No** | Yes | Hidden by `PRIMARY_STAFF_ROLE_KEYS` | **Assignable (Specialized Intake)** | **3 perms in DB**: `dashboard.read`, `patient.create`, `patient.read` (missing `document.read`/`document.upload`) |
| `organization_administrator` | Yes | Yes (20 perms) | **No** | No | **Reserved (Org Admin)** | **20 perms in DB**: all except `platform.manage` and `patient.own.*` |
| `platform_administrator` | Yes | Yes (21 perms) | **No** | No | **Reserved (Platform Operator)** | **19 perms in DB** (missing `document.read`, `document.upload`, `patient.own.*`) |
| `patient` | Yes (`0029`) | **No** | **No** | No (linked via `PatientUserLinkRow`) | **Reserved / Portal-Link Identity** | **3 perms in DB**: `patient.own.read`, `patient.own.document.upload`, `patient.own.correction.request` |

### Key Catalogue Drift Findings
1. **Four DB roles are absent from `catalogue.py`**: `auditor`, `governance_reviewer`, `intake_staff`, and `patient` exist in PostgreSQL (and the first three are in `ASSIGNABLE_ROLE_KEYS` and returned by `GET /roles/catalogue`), yet they are missing from `ROLE_PERMISSIONS`. `PERMISSIONS` in `catalogue.py` also omits `patient.own.read`, `patient.own.document.upload`, and `patient.own.correction.request`.
2. **Permission drift between DB and `catalogue.py`**:
   - `clinician` has `alert.review` in PostgreSQL (`role_permissions`) but not in `ROLE_PERMISSIONS["clinician"]`.
   - `pharmacist` has `document.read` in `ROLE_PERMISSIONS["pharmacist"]` but **not** in PostgreSQL `role_permissions` — meaning a pharmacist reviewing an OCR prescription document relies on `prescription.review` rather than `document.read`, or fails `document.read` checks!
   - `intake_staff` has no `document.upload` or `document.read` in PostgreSQL despite its `RoleRow.description` stating `"Register patients, upload multi-doctor prescriptions, and manage document intake."`
3. **Frontend filtering mismatch**: `frontend/app/settings/page.tsx` filters `/roles/catalogue` using `PRIMARY_STAFF_ROLE_KEYS = new Set(["clinician", "pharmacist"])`, silently hiding `reviewer`, `auditor`, `governance_reviewer`, and `intake_staff` even though the backend catalogue returns all 6. Group B must align backend and frontend so every displayed role is explicitly documented, inspectable, and intentionally supported (or explicitly scoped).

---

## 3. Single-Role-Per-Organization-Membership Model & Implications

**Source**: `backend/app/db/models/identity.py` (`OrganizationMembershipRow`, lines 91–115), `backend/app/authorization/role_service.py` (lines 58–75, 134–216).

- `OrganizationMembershipRow` enforces `UniqueConstraint("organization_id", "user_id", name="uq_org_membership_user")`. Each user can hold **at most one `role_id` per organization**.
- **Consequences in `role_service.py`**:
  - `onboard_member_by_email()` and `assign_role()` **replace** `membership.role_id` in place (`target_membership.role_id = role.id`). They do **not** add a second concurrent role.
  - `revoke_role()` checks `if target_membership.role_id != role.id: return` and then sets `target_membership.status = "revoked"`, which **revokes the member's entire organization access**, not just one badge among multiple roles.
- **UI & API Implication**: `GET /roles/members` returns `"roles": [role_key]` as an array, and `/settings` renders chips with an `×` button next to a single role — visually implying multi-role assignment when the backend actually performs **role replacement** and **membership revocation**.
- **Proposed Decision**: Preserve the single-role-per-membership DB schema in Phase 4.3 (no premature multi-role schema migration) and make both the API (`POST /roles/members/{user_id}` / role-change confirmation) and UI explicitly treat this as **replacing the member's current role** or **revoking membership**, with a clear before/after permission diff.

---

## 4. Privilege & Least-Privilege Boundary Findings

### 4.1 `organization_administrator` Over-Privilege
- **Current state** (`catalogue.py:28` and live DB): `organization_administrator` is granted `frozenset(PERMISSIONS) - {"platform.manage"}` (**20 permissions**), including:
  - Clinical execution & verification: `assessment.run`, `assessment.preview`, `patient.create`, `patient.update`, `document.upload`, `prescription.review`, `prescription.verify`, `prescription.reconcile`, `medication.identity.resolve`, `alert.review`.
- **Risk**: An administrative account (HR/IT/hospital ops) automatically receives clinical decision-making, prescription verification, and medication reconciliation authority without clinical licensure or explicit clinical role assignment.
- **Proposed Least-Privilege Model** *(for deliberate review in Group B/C — do not alter clinical permissions in Group A)*:
  - **Organization Administrator (`organization_administrator`)** should retain operational governance & administration permissions: `organization.manage`, `membership.read`, `membership.role.assign`, `membership.manage`, `audit.read`, `dashboard.read`, plus read-only operational visibility (`alert.read` if needed for non-PHI counts — or `GET /organization/overview` summary counts). It should **not** hold `assessment.run`, `prescription.verify`, `prescription.reconcile`, `medication.identity.resolve`, `alert.review`, or clinical `patient.update` by default.
  - **`governance_reviewer`** in DB currently holds `organization.manage`. It should be restricted to governance/audit/evidence read & review (`audit.read`, `dashboard.read`, `alert.read`, `assessment.read`, `patient.read`) without `organization.manage` (which implies org-wide settings/admin control).

### 4.2 `GET /roles/directory` Global Privacy Defect
- **Source**: `backend/app/api/roles.py:72–114` (`list_all_registered_logins`).
- **Defect**:
  1. Queries `select(ProfileRow).order_by(ProfileRow.display_name, ProfileRow.email)` **globally with no `organization_id` filter** and **no `bind_rls_context` call**.
  2. Any user with `membership.role.assign` in Organization A can enumerate the `user_id`, `email`, `display_name`, and `status` of **every user registered on the entire MediSentry platform**, including patients and staff belonging exclusively to Organization B.
- **Proposed Fix (Group B/C)**:
  - Scope `GET /roles/directory` strictly to users who already have a membership (`OrganizationMembershipRow`), pending/historical access request (`OrganizationAccessRequestRow`), or patient link (`PatientUserLinkRow`) within `context.organization_id`, and call `bind_rls_context(db, context, "membership.role.assign")`.
  - Keep `POST /roles/members` email-based lookup (`onboard_member_by_email`) for adding a known staff email without leaking the global user directory.

---

## 5. Phase 4.3 Acceptance Criteria

1. **Catalogue Integrity**: `catalogue.py` (`PERMISSIONS` and `ROLE_PERMISSIONS`) and live PostgreSQL `roles` / `permissions` / `role_permissions` are 100% aligned, with explicit classification (`assignable` vs `reserved`) and clear descriptions.
2. **Permission Inspection**: Administrators can inspect any role's effective permissions grouped by category, with protected/clinical-risk indicators, search, and side-by-side role comparison — strictly read-only.
3. **Single-Role Clarity & Safe Assignment**: Role changes explicitly show Current Role -> Proposed Role, permissions gained, permissions lost, and clinical workflow impact before confirmation, and record an atomic `AuditEventRow`.
4. **Directory Privacy**: `GET /roles/directory` never returns users outside `context.organization_id` unless they have an existing organization relationship (membership, access request, or patient link in that org).
5. **Membership Safeguards**: Backend prevents removing/downgrading the last active `organization_administrator`, blocks reserved role assignment (`organization_administrator`, `platform_administrator`, `patient`), rejects mutations on `revoked` memberships, and guards concurrent role updates.

---

## 6. Proposed Group B Implementation Plan (Permission Intelligence)

Group B covers **4.3.2 (Effective Permission Inspection)** and **4.3.3 (Permission Classification & Clinical Safeguards)** without breaking existing clinical workflows:

1. **Normalize `backend/app/authorization/catalogue.py`**:
   - Include all 24 canonical permissions (adding `patient.own.*`) with explicit metadata per permission: `category`, `risk_level` (`standard` | `sensitive` | `clinical_verification` | `privileged_admin`), and `protected` flag (`platform.manage`, `organization.manage`, `membership.*`, `prescription.verify`, `medication.identity.resolve`, `assessment.run`).
   - Align `ROLE_PERMISSIONS` entries for `auditor`, `governance_reviewer`, `intake_staff`, `patient`, `clinician`, `pharmacist`, `reviewer`, `organization_administrator`, and `platform_administrator` (documenting any DB alignment migration separately if needed).
2. **Add `GET /roles/catalogue/{role_key}/permissions` (or enrich `GET /roles/catalogue`)**:
   - Returns `{ role: { key, name, description, assignable, reserved }, permissions: [{ code, description, category, risk_level, protected }] }` using `require_permission("membership.read")` and `bind_rls_context`.
   - Rejects unknown `role_key` with `404`.
3. **Fix `GET /roles/directory` Cross-Organization Privacy Defect**:
   - Call `bind_rls_context(db, context, "membership.role.assign")` and restrict `ProfileRow` query to users with a membership, access request, or patient link in `context.organization_id`.
4. **Frontend Read-Only Permission Inspector & Role Comparison UI (`/settings`)**:
   - Add typed Zod schemas in `frontend/lib/organization-api.ts` for role catalogue + effective permissions.
   - Add a read-only **Role & Permission Inspector** panel in `frontend/app/settings/page.tsx` with category grouping, permission search, expand/collapse categories, protected/clinical-authority badges, and a side-by-side **Compare Roles** view.
5. **Group B Tests & Verification**:
   - Add `backend/tests/integration/test_phase4_3_group_b_permission_inspection.py` verifying role permission inspection, unknown role `404`, protected flags, and cross-org directory isolation.
   - Run backend `mypy`, `pytest`, and frontend `typecheck` + `build`.
