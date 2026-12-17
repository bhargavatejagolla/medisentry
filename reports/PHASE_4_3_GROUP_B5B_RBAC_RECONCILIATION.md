# Phase 4.3 Group B5B — Approved RBAC Reconciliation

**Status**: Implemented & verified across application code, Alembic migration `0037`, metadata, and regression tests.  
**Note on Live Production DB**: Per constraint (*"No production migration execution without explicit deployment authorization"*), migration `0037` was verified via `upgrade -> downgrade -> upgrade` on an isolated database in `pytest` and has **not** been executed against the live Supabase database yet. No commits/pushes were made.

---

## 1. Approved D1–D5 Decisions Implemented

- **D1**: Removed `alert.read` from `organization_administrator`; updated `GET /organization/overview` (`backend/app/api/organization.py:94–101`) so `organization.manage` receives **non-PHI aggregate** escalation/safety-finding counts without exposing individual patient alerts.
- **D2**: Reduced `organization_administrator` to the 6 approved administrative grants (`organization.manage`, `membership.read`, `membership.role.assign`, `membership.manage`, `audit.read`, `dashboard.read`), removing 14 clinical/patient/assessment/document/Rx grants.
- **D3**: Introduced `governance.manage` in `backend/app/authorization/catalogue.py` and migration `0037`, updated all 15 governance endpoints (`catalogue.py:159`, `clinical_intelligence.py:85,111,131`, and 11 routes in `medication_intelligence.py`), granted `governance.manage` to `governance_reviewer` + `platform_administrator`, and removed `organization.manage` from `governance_reviewer`.
- **D4**: Added `document.read` to `pharmacist` and `document.read` + `document.upload` to `intake_staff` (routes in `documents.py` and `prescriptions.py` enforce `require_patient_access` and `bind_rls_context`).
- **D5**: Updated `POST /patients/{id}/prescription-jobs/{job_id}/resolve` (`backend/app/api/prescriptions.py:167–178`) from `patient.update` to `require_any_permission("prescription.reconcile", "prescription.review")`, and removed `patient.update` from `pharmacist`.

---

## 2. Files Modified & Created

| File | Change |
| --- | --- |
| `backend/migrations/versions/0037_phase4_3_b5_rbac_reconciliation.py` | Created idempotent, reversible migration (`revision = "0037_phase4_3_b5_rbac"`, `down_revision = "0036_escalation_versioning"`). |
| `backend/app/api/organization.py` | Allowed `organization.manage` to read non-PHI aggregate alert/escalation counts in `GET /organization/overview`. |
| `backend/app/api/prescriptions.py` | Updated `enqueue_prescription_resolution` to `require_any_permission("prescription.reconcile", "prescription.review")`. |
| `backend/app/api/catalogue.py` | Updated `publish_version` to `require_permission("governance.manage")`. |
| `backend/app/api/clinical_intelligence.py` | Updated `seed_demo_fixtures`, `approve_evidence`, and `retire_evidence` to `require_permission("governance.manage")`. |
| `backend/app/api/medication_intelligence.py` | Updated all 11 evidence-source, feedback-approval/export, and model-governance routes to `require_permission("governance.manage")`. |
| `backend/app/authorization/catalogue.py` | Added `governance.manage` to `PERMISSIONS` & `PERMISSION_METADATA`; synced `ROLE_PERMISSIONS` with D1–D5. |
| `backend/tests/integration/test_phase_4_20_release_hardening.py` | Replaced obsolete `patient.write` fixture with `medication.identity.resolve` and `governance.manage`. |
| `backend/tests/integration/test_phase4_3_group_b3a_r_remediation.py` | Updated `governance_reviewer` test fixture to `governance.manage`. |
| `backend/tests/integration/test_phase2_3_to_2_5_clinical_ops.py` | Updated clinical escalation supervisor test fixture (`line 426`) to `clinician | {"organization.manage"}` since non-clinical `organization_administrator` no longer holds `assessment.run`. |
| `backend/tests/integration/test_phase4_3_group_b5b_rbac_reconciliation.py` | Added isolated `0037` `upgrade -> downgrade -> upgrade` and D1–D5 enforcement tests. |

---

## 3. Before / After Role Grant Counts

| Role | Before `0037` | After `0037` | Net Change |
| --- | --- | --- | --- |
| `organization_administrator` | 20 | **6** | `-14` clinical/PHI/document grants |
| `governance_reviewer` | 6 | **6** | `-organization.manage`, `+governance.manage` |
| `pharmacist` | 12 | **12** | `+document.read`, `-patient.update` |
| `intake_staff` | 3 | **5** | `+document.read`, `+document.upload` |
| `platform_administrator` | 19 | **22** | `+governance.manage`, `+document.read`, `+document.upload` |
| `clinician` | 15 | **15** | Unchanged (`catalogue.py` synced) |
| `reviewer` | 9 | **9** | Unchanged |
| `auditor` | 5 | **5** | Unchanged |
| `patient` | 3 | **3** | Unchanged |

---

## 4. Verification Results

- **Backend `mypy app`**: `Success: no issues found in 188 source files`.
- **Backend `pytest`** (11 test modules): **`17 passed`** in `53.96s`, 0 failures, 0 skipped:
  - `test_phase4_3_group_b5b_rbac_reconciliation.py` (isolated `0037` `upgrade -> downgrade -> upgrade` + D1–D5 enforcement + B3B API reflection)
  - `test_phase_4_20_release_hardening.py` (3/3 passed)
  - `test_phase4_3_group_b3b_permission_intelligence.py` (including live PostgreSQL `NOBYPASSRLS`)
  - `test_phase4_3_group_b3a_r_remediation.py`
  - `test_phase4_3_group_b2_directory_privacy.py` (including live PostgreSQL `NOBYPASSRLS`)
  - `test_phase4_1_organization_overview.py`
  - `test_phase4_2_staff_and_access_requests.py`
  - `test_phase2_3_to_2_5_clinical_ops.py`
  - `test_phase2_pharmacist_command_center.py`
  - `test_phase10_6_three_role_rbac.py`
  - `test_phase10_10_unified_onboarding.py`
- **Frontend**: `npm run typecheck` (`tsc --noEmit`) and `npm run build` (`next build`, `17/17` static pages + dynamic routes) exited `0`.

---

## 5. Remaining Risks & Next Step (B5C)

- Migration `0037_phase4_3_b5_rbac_reconciliation.py` has been verified on an isolated DB and must be applied to the target PostgreSQL database (`alembic upgrade head`) during authorized deployment in **Group B5C** before running live-DB B5C release verification.
