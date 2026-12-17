# Phase 4.3 Group B1 — Canonical RBAC Reconciliation

**Baseline Commit**: `131ff04` (`origin/main`)  
**Mode**: Read-only reconciliation and design specification. **No code, migration, or database grants were modified in this group.**

---

## 1. Independent Verification Evidence

| Source Layer | Verified Counts & Findings | Source Reference |
| --- | --- | --- |
| Python Canonical Catalogue | **5 roles** in `ROLE_PERMISSIONS`, **21 permissions** in `PERMISSIONS` | `backend/app/authorization/catalogue.py:3–50` |
| Role Service Allowlist | **6 assignable role keys** in `ASSIGNABLE_ROLE_KEYS` (`clinician`, `reviewer`, `pharmacist`, `intake_staff`, `governance_reviewer`, `auditor`) | `backend/app/authorization/role_service.py:20–27` |
| Migration Seed Chain | `0003` (15 perms, 4 roles) -> `0028` (`+4` roles, `clinician +alert.review`) -> `0029` (`+3` `patient.own.*` perms, `+patient` role) -> `0033` (`+3` `prescription.*` perms) -> `0034` (`+1` `medication.identity.resolve`) | `backend/migrations/versions/0003_*.py`, `0028_*.py`, `0029_*.py`, `0033_*.py`, `0034_*.py` |
| Live PostgreSQL Database | **9 `RoleRow` records**, **24 `PermissionRow` records**, **0 missing role descriptions**, **0 missing permission descriptions** | Read-only SQLAlchemy inspection (`RoleRow`, `PermissionRow`, `RolePermissionRow`) |
| Frontend Role Selector | Filters `/roles/catalogue` to `PRIMARY_STAFF_ROLE_KEYS = {"clinician", "pharmacist"}` | `frontend/app/settings/page.tsx:58, 128–129` |
| Backend Route Checks | Found 1 undefined permission string `"patient.write"` used in `require_permission("patient.write")` | `backend/app/api/catalogue.py:212, 235` |

---

## 2. Complete Role Reconciliation Matrix

| Role Key | DB `RoleRow` | DB Grants | `catalogue.py` `ROLE_PERMISSIONS` | `ASSIGNABLE_ROLE_KEYS` | `/settings` UI | Status & Drift |
| --- | --- | --- | --- | --- | --- | --- |
| `organization_administrator` | Yes | 20 | 20 (`PERMISSIONS - {"platform.manage"}`) | No (Reserved) | Hidden | **Over-privileged**: inherits clinical execution/verification grants |
| `platform_administrator` | Yes | 19 | 21 (`PERMISSIONS`) | No (Reserved) | Hidden | **Inconsistent**: DB missing `document.read`, `document.upload`, `patient.own.*` |
| `clinician` | Yes | 15 | 14 (missing `alert.review`) | Yes | Shown | **Drift**: migration `0028` granted `alert.review` in DB, `catalogue.py` omitted it |
| `pharmacist` | Yes | 12 | 13 (includes `document.read`) | Yes | Shown | **Drift**: `catalogue.py` includes `document.read`, DB `0028` never granted `document.read` |
| `reviewer` | Yes | 9 | 9 | Yes | Hidden | **Consistent** between DB and `catalogue.py`; hidden by UI filter |
| `auditor` | Yes (`0028`) | 5 | **Not defined** | Yes | Hidden | **Missing from `catalogue.py`** |
| `governance_reviewer` | Yes (`0028`) | 6 | **Not defined** | Yes | Hidden | **Missing from `catalogue.py`** + holds `organization.manage` in DB (risk) |
| `intake_staff` | Yes (`0028`) | 3 | **Not defined** | Yes | Hidden | **Missing from `catalogue.py`** + lacks `document.read`/`document.upload` despite description |
| `patient` | Yes (`0029`) | 3 | **Not defined** | No (Portal Link) | Hidden | **Missing from `catalogue.py`** |

---

## 3. Complete Permission Reconciliation Matrix (24 Canonical + 1 Orphaned Route Reference)

| Permission Code | DB `PermissionRow` | `catalogue.py` `PERMISSIONS` | Used in API/Frontend? | Category & Risk Classification |
| --- | --- | --- | --- | --- |
| `patient.read` | Yes (`0003`) | Yes | Yes (`patients`, `clinical`, `pharmacy`, `catalogue`, `reconciliation`) | Patient Access · Sensitive |
| `patient.create` | Yes (`0003`) | Yes | Yes (`patients.py`) | Patient Access · Sensitive |
| `patient.update` | Yes (`0003`) | Yes | Yes (`patients`, `clinical`, `portal`, `prescriptions`, `alerts`) | Patient Access · Clinical Write |
| `patient.own.read` | Yes (`0029`) | **No** | Yes (`portal.py` / patient-link auth) | Patient Self-Service · Sensitive |
| `patient.own.document.upload` | Yes (`0029`) | **No** | Yes (`portal.py`) | Patient Self-Service · Standard |
| `patient.own.correction.request` | Yes (`0029`) | **No** | Yes (`portal.py`) | Patient Self-Service · Standard |
| `assessment.preview` | Yes (`0003`) | Yes | Yes (`assessments.py`) | Clinical Assessment · Standard |
| `assessment.run` | Yes (`0003`) | Yes | Yes (`assessments.py`, `alerts.py` resolve/dismiss/escalate) | Clinical Assessment · **Clinical Verification** |
| `assessment.read` | Yes (`0003`) | Yes | Yes (`assessments.py`) | Clinical Assessment · Sensitive |
| `alert.read` | Yes (`0003`) | Yes | Yes (`alerts`, `workqueue`, `pharmacy`, `organization`) | Safety Alerts · Sensitive |
| `alert.review` | Yes (`0003`) | Yes | Yes (`alerts.py`, `pharmacy.py`) | Safety Alerts · **Clinical Verification** |
| `dashboard.read` | Yes (`0003`) | Yes | Yes (`dashboard.py`) | Organization Ops · Standard |
| `document.read` | Yes (`0003`) | Yes | Yes (`documents.py`, `prescriptions.py`) | Documents · Sensitive |
| `document.upload` | Yes (`0003`) | Yes | Yes (`documents.py`, `prescriptions.py`) | Documents · Sensitive |
| `prescription.review` | Yes (`0033`) | Yes | Yes (`prescriptions.py`, `pharmacy.py`, `catalogue.py`) | Prescription Workflow · Sensitive |
| `prescription.verify` | Yes (`0033`) | Yes | Yes (`prescriptions.py`, `reconciliation.py`) | Prescription Workflow · **Clinical Verification** |
| `prescription.reconcile` | Yes (`0033`) | Yes | Yes (`prescriptions.py`, `reconciliation.py`) | Prescription Workflow · **Clinical Verification** |
| `medication.identity.resolve` | Yes (`0034`) | Yes | Yes (`catalogue.py`, `reconciliation.py`) | Medication Identity · **Clinical Verification** |
| `membership.read` | Yes (`0003`) | Yes | Yes (`roles.py`, `organization.py`) | Staff & Membership · Privileged |
| `membership.role.assign` | Yes (`0003`) | Yes | Yes (`roles.py`, `alerts.py` assignable clinicians) | Staff & Membership · **Privileged Admin** |
| `membership.manage` | Yes (`0003`) | Yes | Yes (`auth` / membership lifecycle) | Staff & Membership · **Privileged Admin** |
| `audit.read` | Yes (`0003`) | Yes | Yes (`audit.py`, `organization.py`) | Audit & Governance · Sensitive |
| `organization.manage` | Yes (`0003`) | Yes | Yes (`organization.py`, `catalogue.py`, `alerts.py` supervisor override) | Governance · **Privileged Admin** |
| `platform.manage` | Yes (`0003`) | Yes | Yes (`alerts.py` supervisor override; reserved) | Platform Admin · **Protected Platform** |
| `patient.write` *(Orphaned)* | **No** | **No** | **Yes** (`backend/app/api/catalogue.py:212, 235`) | **Defect**: non-existent permission code always returns `403` |

---

## 4. Investigation: `organization_administrator` Over-Privilege & Least-Privilege Proposal

### Current State (`catalogue.py:28` & Live DB)
`organization_administrator` currently receives `frozenset(PERMISSIONS) - {"platform.manage"}` (20 permissions), granting automatic clinical execution and verification authority (`assessment.run`, `prescription.verify`, `prescription.reconcile`, `medication.identity.resolve`, `alert.review`, `patient.create`, `patient.update`, `document.upload`).

### Proposed Least-Privilege `organization_administrator` Permission Set
Based on actual `/settings` and administrative service dependencies:
- **Retain (Core Administration & Governance — 8 permissions)**:
  - `organization.manage` (`GET /organization/overview`, org governance, escalation supervisor override where authorized)
  - `membership.read` (`GET /roles/catalogue`, `GET /roles/members`, `GET /organization/overview`)
  - `membership.role.assign` (`GET /roles/directory`, `POST/DELETE /roles/members/*`, `GET/POST /roles/access-requests/*`)
  - `membership.manage` (membership suspension/reactivation governance)
  - `audit.read` (`GET /audit/events`, `GET /organization/overview` 24h audit count & timeline)
  - `dashboard.read` (`GET /dashboard/*`, `GET /organization/overview` context)
  - `alert.read` (allows `GET /organization/overview` to display non-PHI `active_escalations` and `open_safety_findings` counts — or can be decoupled into `organization.manage` on the summary endpoint if `alert.read` is removed)
  - `patient.read` *(only if required for `approve_org_access_request` patient-link verification; **unresolved decision below**)*
- **Remove from `organization_administrator` (12 clinical/document grants)**:
  - `assessment.preview`, `assessment.run`, `assessment.read`
  - `alert.review`
  - `prescription.review`, `prescription.verify`, `prescription.reconcile`
  - `medication.identity.resolve`
  - `patient.create`, `patient.update`
  - `document.read`, `document.upload`

> **Note**: Existing `/settings` and `GET /organization/overview` continue to work with these retained permissions. No live grants are changed until this mapping is explicitly approved and tested.

---

## 5. Single-Role-Per-Membership Model Confirmation

- `OrganizationMembershipRow` (`backend/app/db/models/identity.py:94`) enforces `UniqueConstraint("organization_id", "user_id", name="uq_org_membership_user")`.
- `assign_role()` (`backend/app/authorization/role_service.py:134–176`) **replaces** `target_membership.role_id` in place.
- `revoke_role()` (`backend/app/authorization/role_service.py:179–216`) sets `target_membership.status = "revoked"`, removing the member's entire organization access.
- **Preservation Decision**: Keep this single-role-per-membership schema in Phase 4.3 and reflect it accurately in API responses, permission-diff confirmation dialogs, and UI copy.

---

## 6. Migration Impact, Rollback Plan & Unresolved Decisions

1. **Migration Impact (Future Group C/D, if approved)**:
   - Removing clinical permissions from `organization_administrator` and `organization.manage` from `governance_reviewer`, plus granting `document.read` to `pharmacist` and `document.read`/`document.upload` to `intake_staff`, will require a deterministic Alembic migration updating `role_permissions` (and syncing `catalogue.py`).
   - Fixing `require_permission("patient.write")` in `backend/app/api/catalogue.py:212, 235` to `patient.update` or `organization.manage` (no migration required).
2. **Rollback Plan**:
   - Any future `role_permissions` migration must implement a symmetric `downgrade()` restoring the exact prior `(role_id, permission_id)` tuples (deterministic UUIDs via `_id(namespace, key)`).
3. **Unresolved Decisions Requiring Sign-Off Before Changing Grants**:
   - **D1**: Should `organization_administrator` retain `alert.read` / `patient.read` for operational overview & patient-link verification, or should `GET /organization/overview` expose aggregate counts under `organization.manage` without `alert.read`?
   - **D2**: Should `reviewer`, `auditor`, `governance_reviewer`, and `intake_staff` all be exposed in `/settings` once `catalogue.py` and DB grants are reconciled, or should `/settings` group them into **Primary Clinical Roles** (`clinician`, `pharmacist`) and **Specialized Governance & Intake Roles**?
   - **D3**: Should `catalogue.py:212, 235` (`"patient.write"`) be mapped to `organization.manage` or `patient.update`?

---

## 7. Group B2 Plan — Directory Privacy & Organization Isolation

1. **Fix `GET /roles/directory` in `backend/app/api/roles.py`**:
   - Add `bind_rls_context(db, context, "membership.role.assign")`.
   - Replace the global `select(ProfileRow)` query with an organization-scoped query returning only `ProfileRow` users who have **at least one** of:
     - `OrganizationMembershipRow` in `context.organization_id` (any non-revoked status, or all statuses in org),
     - `OrganizationAccessRequestRow` in `context.organization_id`, or
     - `PatientUserLinkRow` in `context.organization_id`.
2. **Add Cross-Organization Directory Isolation Tests**:
   - Seed Organization A and Organization B with distinct users and overlapping activity.
   - Verify Org A's admin cannot see Org B-only users in `GET /roles/directory`, even with direct HTTP calls.
   - Verify `POST /roles/members` email onboarding still works cleanly without exposing global user enumeration.
