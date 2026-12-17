# Phase 4.3 Group B3A-R — Runtime Authorization Defect Remediation

**Status**: Implemented & verified (no commits/pushes, per task scope; no migrations required).

---

## 1. Root Cause

Four production endpoints enforced `require_permission("patient.write")` and bound `app.permission = "patient.write"` via `bind_rls_context()`. Because `"patient.write"` does not exist in `backend/app/authorization/catalogue.py` (`PERMISSIONS`), any Alembic seed migration (`0003`–`0034`), or live PostgreSQL `permissions` / `role_permissions`, every user in production (including `pharmacist`, `clinician`, `reviewer`, `governance_reviewer`, and `organization_administrator`) received `403 Insufficient permission` on all four endpoints.

---

## 2. Permission Mapping

| Endpoint | Current Permission | Remediated Permission | Reason | Roles Currently Holding Remediated Permission |
| --- | --- | --- | --- | --- |
| `POST /medications/aliases/suggestions/{suggestion_id}/approve` (`catalogue.py:212`) | `patient.write` | `medication.identity.resolve` | Approves a proposed brand/synonym alias into canonical `MedicationAliasRow` | `pharmacist`, `clinician` (plus admins) |
| `POST /medications/aliases/suggestions/{suggestion_id}/reject` (`catalogue.py:235`) | `patient.write` | `medication.identity.resolve` | Rejects a proposed medication alias suggestion with review reason | `pharmacist`, `clinician` (plus admins) |
| `POST /clinical/evidence/{evidence_id}/approve` (`clinical_intelligence.py:111`) | `patient.write` | `organization.manage` | Approves clinical evidence governance records; matches sibling `POST /clinical/evidence/{evidence_id}/retire` (`line 131`) | `governance_reviewer`, `organization_administrator`, `platform_administrator` |
| `POST /medications/intelligence/feedback` (`medication_intelligence.py:319`) | `patient.write` | `require_any_permission("medication.identity.resolve", "prescription.review")` | Submits draft reviewer feedback on medication identity predictions (separate from `POST /medications/intelligence/feedback/{id}/approve` which requires `organization.manage`); matches `POST /medications/resolve` (`catalogue.py:103`) | `pharmacist`, `clinician`, `reviewer` (plus admins) |

---

## 3. Implementation Details & Before/After Behavior

- **`backend/app/api/catalogue.py` (lines 208–246)**: Updated `approve_suggestion` and `reject_suggestion` to require `medication.identity.resolve` and bind `bind_rls_context(db, context, "medication.identity.resolve")`.
- **`backend/app/api/clinical_intelligence.py` (lines 108–125)**: Updated `approve_evidence` to require `organization.manage` and bind `bind_rls_context(db, context, "organization.manage")`.
- **`backend/app/api/medication_intelligence.py` (lines 9–14, 316–330)**: Imported `require_any_permission` and updated `post_submit_feedback` to require `medication.identity.resolve` or `prescription.review`, binding the matched permission via `bind_rls_context`.
- **Before**: All 4 endpoints returned `403` for all users in PostgreSQL-backed environments.
- **After**:
  - `pharmacist` / `clinician` can approve/reject alias suggestions and submit intelligence feedback, but are blocked (`403`) from approving clinical evidence.
  - `reviewer` can submit intelligence feedback, but is blocked (`403`) from approving/rejecting alias suggestions or clinical evidence.
  - `governance_reviewer` can approve clinical evidence, while `auditor` is blocked (`403`) on all 4 endpoints with zero DB mutations.
  - Patient portal authorization (`patient.own.*` via `PatientUserLinkRow` in `portal.py`) remains completely untouched.

---

## 4. Verification Results

- **Backend `mypy app`**: `Success: no issues found in 188 source files`.
- **Backend `pytest`** (`test_phase4_3_group_b3a_r_remediation.py`, `test_phase4_3_group_b2_directory_privacy.py`, `test_phase4_1_organization_overview.py`, `test_phase4_2_staff_and_access_requests.py`, `test_phase10_6_three_role_rbac.py`, `test_phase10_10_unified_onboarding.py`): **`7 passed`** in `33.31s`, including:
  - Authorized/unauthorized role checks and zero-mutation verification on `403` across all 4 endpoints.
  - Cross-organization `403` rejection.
  - Live PostgreSQL `NOBYPASSRLS` directory isolation (`test_phase4_3_group_b2_live_postgresql_rls_directory_isolation`) and patient-portal RBAC (`test_phase10_6_three_role_rbac`).

---

## 5. Remaining Policy Decisions (Group B3A-S / B5)

1. **`governance_reviewer` vs `organization.manage`**: Currently `approve_evidence`, `retire_evidence`, `publish_version`, and `post_approve_feedback` all use `organization.manage`, which both `organization_administrator` and `governance_reviewer` hold. In Group B3A-S, decide whether clinical governance approvals should use a dedicated `governance.approve` permission so `governance_reviewer` no longer needs `organization.manage`.
2. **`organization_administrator` least privilege**: Decide which clinical permissions (`assessment.run`, `prescription.verify`, `medication.identity.resolve`, `alert.review`, `patient.update`) to remove from `organization_administrator` in Group B5.
