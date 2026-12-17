# Phase 4.3 Group B3A — Runtime RBAC Source-of-Truth Audit

**Baseline**: Commit `131ff04` + Group B2 directory isolation (`backend/app/api/roles.py`)  
**Mode**: Read-only inspection and audit. **No role grants, migrations, clinical logic, or database records were modified.**

---

## 1. Executive Summary

- **Runtime Source of Truth**: Runtime authorization (`load_authorization_context()` in `backend/app/authorization/permissions.py:61–96`) reads **exclusively from PostgreSQL** (`organization_memberships`, `roles`, `role_permissions`, `permissions`). Python's `ROLE_PERMISSIONS` in `backend/app/authorization/catalogue.py:27–50` is **not** consulted at runtime; it is only metadata/test fixture data.
- **Critical Runtime Bug (`patient.write`)**: Four production endpoints (`catalogue.py:212`, `catalogue.py:235`, `clinical_intelligence.py:111`, `medication_intelligence.py:319`) enforce `require_permission("patient.write")`, a permission code that does not exist in `PERMISSIONS`, any migration, or live PostgreSQL `permissions` — causing `403 Insufficient permission` for every user in production.
- **Catalogue & Live DB Drift**: PostgreSQL holds **9 roles** and **24 permissions**, while `catalogue.py` defines **5 roles** and **21 permissions**. Three roles in `ASSIGNABLE_ROLE_KEYS` (`auditor`, `governance_reviewer`, `intake_staff`) and the `patient` role have no `ROLE_PERMISSIONS` entry in `catalogue.py`, and `clinician` / `pharmacist` grants disagree between Python and PostgreSQL.
- **Privilege Escalation Risks**: `organization_administrator` inherits all 20 non-platform permissions (including clinical verification/assessment execution), and `governance_reviewer` holds `organization.manage` in PostgreSQL.

---

## 2. Runtime Source-of-Truth Determination

1. **Active Authority (`backend/app/authorization/permissions.py:61–167`)**:
   - `require_permission()` / `require_any_permission()` validate `X-Organization-ID`, bind PostgreSQL session GUCs (`app.user_id`, `app.organization_id`, `app.permission`), and call `load_authorization_context(db, user.id, organization_id)`.
   - `load_authorization_context()` verifies `ProfileRow.status == "active"`, `OrganizationMembershipRow.status == "active"`, `OrganizationRow.status == "active"`, and joins `RoleRow -> RolePermissionRow -> PermissionRow` for `membership.role_id`.
2. **Role of `catalogue.py` (`backend/app/authorization/catalogue.py:1–50`)**:
   - Never imported by runtime authorization (`permissions.py` or `role_service.py`). Only imported by integration tests (`test_phase1_3_cross_role_lifecycle.py`, `test_phase2_3_to_2_5_clinical_ops.py`, `test_phase2_pharmacist_command_center.py`).
3. **Scope & Migration Ordering**:
   - Role permissions (`role_permissions`) are **global per `RoleRow`**, while memberships (`organization_memberships`) are **organization-scoped** (`UniqueConstraint("organization_id", "user_id")`).
   - Seed chain (`0003` -> `0028` -> `0029` -> `0033` -> `0034`) is strictly additive: `0028` added 4 roles + `clinician` `alert.review`; `0029` added `patient` + 3 `patient.own.*` perms; `0033` added 3 `prescription.*` perms; `0034` added `medication.identity.resolve`.

---

## 3. Complete Permission Inventory (24 Canonical + 1 Undefined)

| Permission Code | API Routes | `catalogue.py` `PERMISSIONS` | Live PostgreSQL | Status / Notes |
| --- | --- | --- | --- | --- |
| `patient.read` | 40 routes (`patients`, `clinical`, `catalogue`, `pharmacy`, `reconciliation`, `monitoring`, etc.) | Yes | Yes (`0003`) | Active |
| `patient.create` | `patients.py:82` | Yes | Yes (`0003`) | Active |
| `patient.update` | 21 routes (`patients`, `clinical`, `medications`, `monitoring`, `portal:827`, `prescriptions:167`) | Yes | Yes (`0003`) | Active (note: `prescriptions:167` & `portal:827` also use it) |
| `patient.own.read` | 0 `require_permission` routes (`auth.py:141` + `portal.py` link check) | **No** | Yes (`0029`) | Enforced via `PatientUserLinkRow` in `portal.py` & synthesized in `/auth/me` |
| `patient.own.document.upload` | 0 `require_permission` routes (`auth.py:141` + `portal.py` link check) | **No** | Yes (`0029`) | Enforced via `PatientUserLinkRow` in `portal.py` |
| `patient.own.correction.request` | 0 `require_permission` routes (`auth.py:141` + `portal.py` link check) | **No** | Yes (`0029`) | Enforced via `PatientUserLinkRow` in `portal.py` |
| `assessment.preview` | `assessments.py:22` | Yes | Yes (`0003`) | Active |
| `assessment.run` | `assessments.py:32`, `alerts.py:371` (+ inline in `alerts.py:64`, `reconciliation.py:512`) | Yes | Yes (`0003`) | Clinical execution |
| `assessment.read` | `assessments.py:45,56,71,83,95` | Yes | Yes (`0003`) | Active |
| `alert.read` | `alerts.py:94,133,146,216`, `workqueue.py:25`, `organization.py` | Yes | Yes (`0003`) | Active |
| `alert.review` | `alerts.py:51,61,108,252`, `pharmacy.py:72` | Yes | Yes (`0003`) | Clinical/pharmacist alert workflow |
| `dashboard.read` | `dashboard.py:17` | Yes | Yes (`0003`) | Active |
| `document.read` | `documents.py:50,61`, `prescriptions.py:50,88,98,109,136` | Yes | Yes (`0003`) | Active (`pharmacist` lacks this in live DB!) |
| `document.upload` | `documents.py:22`, `prescriptions.py:67` | Yes | Yes (`0003`) | Active (`intake_staff` lacks this in live DB!) |
| `prescription.review` | `prescriptions.py:251..331`, `pharmacy.py:72,507`, `catalogue.py:103` | Yes | Yes (`0033`) | Active |
| `prescription.verify` | `prescriptions.py:309,320`, `pharmacy.py:72`, `reconciliation.py:511` | Yes | Yes (`0033`) | Clinical verification |
| `prescription.reconcile` | `prescriptions.py:220,240`, `reconciliation.py:263..473`, `pharmacy.py:72` | Yes | Yes (`0033`) | Clinical reconciliation |
| `medication.identity.resolve` | `catalogue.py:103`, `reconciliation.py` inline, `pharmacy.py` | Yes | Yes (`0034`) | Clinical identity resolution |
| `membership.read` | `roles.py:66,165`, `organization.py:36` | Yes | Yes (`0003`) | Active |
| `membership.role.assign` | `roles.py:77,204..396`, `alerts.py` | Yes | Yes (`0003`) | Privileged admin |
| `membership.manage` | **0 routes** (RLS `0004:139` only) | Yes | Yes (`0003`) | Unused on API routes; `roles.py` uses `membership.role.assign` |
| `audit.read` | `audit.py:22`, `medication_intelligence.py:308,413,427`, `observability.py:24`, `organization.py` | Yes | Yes (`0003`) | Active |
| `organization.manage` | `organization.py:36`, `catalogue.py:159`, `clinical_intelligence.py:85,131`, `medication_intelligence.py:248..558` (11 routes), `alerts.py:386` | Yes | Yes (`0003`) | Overloaded: governance + org settings |
| `platform.manage` | **0 `require_permission` routes** (`alerts.py:387` inline only) | Yes | Yes (`0003`) | Reserved platform operator |
| **`patient.write`** | **`catalogue.py:212,235`**, **`clinical_intelligence.py:111`**, **`medication_intelligence.py:319`** | **No** | **No** | **CRITICAL BUG**: Undefined permission always returns `403` |

---

## 4. Nine-Role Live Permission Matrix

| Role (`RoleRow`) | Assignable (`role_service.py`) | Reserved | Live DB Grants | Unexpected / Missing Grants |
| --- | --- | --- | --- | --- |
| `organization_administrator` | No | Yes | 20 (`PERMISSIONS - {"platform.manage"}`) | **Unexpected**: `assessment.run`, `prescription.verify`, `medication.identity.resolve`, `alert.review`, `patient.update`, `document.upload` |
| `platform_administrator` | No | Yes | 19 | **Missing vs `catalogue.py`**: `document.read`, `document.upload` |
| `clinician` | Yes | No | 15 (`+alert.review`) | Matches intended clinical workflow (`0028` added `alert.review`); `catalogue.py` is stale (14) |
| `pharmacist` | Yes | No | 12 | **Missing**: `document.read` (needed to view uploaded Rx images in `/pharmacy`; present in `catalogue.py`) |
| `reviewer` | Yes | No | 9 | Matches `catalogue.py` |
| `governance_reviewer` | Yes | No | 6 | **Unexpected**: holds `organization.manage` (grants org settings & supervisor override!) |
| `auditor` | Yes | No | 5 | Read-only audit/patient/assessment/alert/dashboard |
| `intake_staff` | Yes | No | 3 | **Missing**: `document.read`, `document.upload` (cannot upload prescriptions despite description) |
| `patient` | No | Yes (Portal) | 3 (`patient.own.*`) | Not in `catalogue.py`; portal routes use `PatientUserLinkRow` directly |

---

## 5. API Enforcement & Clinical Safeguards Audit

- **Clinical Operations**:
  - `assessment.run` (`assessments.py:32`, `alerts.py:371,64`, `reconciliation.py:512`) -> properly restricted to `clinician` (plus over-privileged `organization_administrator` / `platform_administrator`).
  - `prescription.verify` (`prescriptions.py:309,320`, `reconciliation.py:511`) -> properly restricted to `clinician`, `pharmacist` (plus admins).
  - `prescription.reconcile` (`prescriptions.py:220,240`, `reconciliation.py:263..473`) -> `clinician`, `pharmacist`, `reviewer` (plus admins).
  - `medication.identity.resolve` (`catalogue.py:103` via `require_any_permission`) -> `clinician`, `pharmacist` (plus admins).
  - `alert.review` (`alerts.py:51,61,108,252`) -> `resolve`/`dismiss` additionally require `assessment.run` (`alerts.py:64`), keeping final clinical resolution restricted.
  - `patient.update` -> used broadly across clinical context, medications, monitoring, and `prescriptions.py:167` / `portal.py:827`.
  - `document.upload` (`documents.py:22`, `prescriptions.py:67`) -> `clinician` only in live DB (`pharmacist` and `intake_staff` lack it).
- **Broken `patient.write` Routes (4 endpoints)**:
  - `catalogue.py:212` (`approve_suggestion`) & `catalogue.py:235` (`reject_suggestion`) -> alias suggestion governance (intended: `medication.identity.resolve` or `organization.manage`).
  - `clinical_intelligence.py:111` (`approve_evidence`) -> evidence approval (intended: `organization.manage` or dedicated governance permission, matching lines `85` & `131` in the same file!).
  - `medication_intelligence.py:319` (`post_submit_feedback`) -> reviewer feedback submission (intended: `medication.identity.resolve` or `prescription.review`).

---

## 6. Security & Privilege Escalation Findings

| Severity | Finding | Location |
| --- | --- | --- |
| **Critical** | 4 API routes require undefined permission `"patient.write"`, permanently returning `403` in production | `catalogue.py:212,235`, `clinical_intelligence.py:111`, `medication_intelligence.py:319` |
| **High** | `organization_administrator` inherits clinical execution & verification (`assessment.run`, `prescription.verify`, `medication.identity.resolve`, `alert.review`, `patient.update`) | `0003`, `0033`, `0034`, `catalogue.py:28` |
| **High** | `governance_reviewer` holds `organization.manage` in live PostgreSQL (`0028:53`), granting organization-wide management & escalation supervisor override (`alerts.py:386`) | `0028_granular_hospital_roles.py:53` |
| **Medium** | Python `ROLE_PERMISSIONS` (`catalogue.py`) diverges from live PostgreSQL (`clinician`, `pharmacist`, missing 4 roles & 3 `patient.own.*` permissions) | `backend/app/authorization/catalogue.py` |
| **Medium** | `pharmacist` lacks `document.read` in live DB despite `catalogue.py` and `RoleRow.description`; `intake_staff` lacks `document.upload`/`document.read` | `0028_granular_hospital_roles.py:24–43` |
| **Low** | `membership.manage` is unused by any API route (`roles.py` uses `membership.role.assign` everywhere) | `backend/app/api/roles.py` |

---

## 7. Proposed Canonical Permission Metadata Structure (for Group B3B)

```python
@dataclass(frozen=True)
class PermissionMeta:
    code: str
    description: str
    category: str          # e.g. "patient_records", "clinical_assessments", "safety_alerts", "prescription_workflows", "medication_identity", "documents", "membership", "governance", "platform"
    risk_level: str        # "standard" | "sensitive" | "clinical_verification" | "privileged_admin" | "platform_reserved"
    protected: bool        # True for clinical verification & admin/platform controls
```

---

## 8. Recommended Remediation Order & Unresolved Policy Decisions

1. **Group B3B (Next)**: Build read-only `GET /roles/catalogue/{role_key}/permissions` reading **live PostgreSQL `role_permissions`** (the true runtime authority) enriched with `PermissionMeta` (`category`, `risk_level`, `protected`) and `assignable`/`reserved` flags.
2. **Group B4**: Build the read-only Permission Inspector & Role Comparison UI in `/settings`.
3. **Group B5 (Policy-Approved Migration)**:
   - Replace `patient.write` on the 4 broken endpoints after policy approval.
   - Apply least-privilege `organization_administrator` & `governance_reviewer` grants via deterministic Alembic migration + sync `catalogue.py`.
   - Grant `document.read` to `pharmacist` and `document.read`/`document.upload` to `intake_staff` if approved.

### Unresolved Decisions Requiring Human Approval Before Group B5
1. **D1 (`patient.write` replacement)**: Map `approve_evidence` to `organization.manage` (or a new `governance.approve` permission), `aliases/suggestions/*` to `medication.identity.resolve`, and `intelligence/feedback` to `prescription.review` / `medication.identity.resolve`?
2. **D2 (`organization_administrator` least privilege)**: Confirm removing `assessment.*`, `alert.review`, `prescription.*`, `medication.identity.resolve`, `patient.create`, `patient.update`, `document.*` from `organization_administrator` while keeping `alert.read` / `organization.manage` / `membership.*` / `audit.read` / `dashboard.read`.
3. **D3 (`governance_reviewer`)**: Confirm removing `organization.manage` from `governance_reviewer` (and introducing a dedicated governance permission if needed for `clinical_intelligence` / `medication_intelligence`).
4. **D4 (`pharmacist` & `intake_staff`)**: Confirm granting `document.read` to `pharmacist` and `document.read` + `document.upload` to `intake_staff` in PostgreSQL.
