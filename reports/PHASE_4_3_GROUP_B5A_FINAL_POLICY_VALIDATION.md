# Phase 4.3 Group B5A — Final RBAC Policy Impact Validation

**Status**: Read-only validation complete. **No code changes, migrations, live database writes, or grant modifications were performed.**  
**Baseline**: Working tree through Group B4 (commit `131ff04` + B2 + B3A-R + B3B + B4).

---

## 1. Executive Summary

Every one of the five policy decisions (**D1–D5**) from Group B3A-S has been validated against the actual backend routes, service functions, RLS bindings, and frontend consumers:

- **D1 & D2 (`organization_administrator`)**: Remove `alert.read` and `patient.read` (plus the 11 clinical execution/verification/write grants) from `organization_administrator`. Update `GET /organization/overview` (`organization.py:92`) so `organization.manage` receives **non-PHI aggregate** escalation/finding counts without needing `alert.read`. `approve_org_access_request` (`roles.py:259`) already uses `membership.role.assign` and does **not** need `patient.read`.
- **D3 (`governance.manage`)**: Introduce **`governance.manage`**, assign it to `governance_reviewer` (and `platform_administrator`), move the **15 clinical-intelligence / catalogue-publishing / ML-feedback governance endpoints** from `organization.manage` to `governance.manage`, and remove `organization.manage` from `governance_reviewer`.
- **D4 (`document.read` & `document.upload`)**: Grant `document.read` to `pharmacist` (required for `GET /patients/{id}/documents/{doc_id}/download` and prescription job endpoints in `prescriptions.py:50–136`) and grant `document.read` + `document.upload` to `intake_staff`.
- **D5 (`pharmacist` `patient.update` vs `prescription.reconcile`)**: Update `POST /patients/{id}/prescription-jobs/{job_id}/resolve` (`prescriptions.py:167`) from `patient.update` to `require_any_permission("prescription.reconcile", "prescription.review")`, then remove `patient.update` from `pharmacist` so pharmacists cannot mutate clinical diagnoses/allergies/observations (`clinical.py`).

---

## 2. D1–D5 Recommendation & Impact Table

| Decision | Current Grant | Actual Usage & Risk | Recommended Change | Code & Migration Impact |
| --- | --- | --- | --- | --- |
| **D1**: `organization_administrator` + `alert.read` | Granted (`0003`) | `organization.py:92` uses `alert.read` for non-PHI summary counts, **but** `alerts.py:94,133,146,216` exposes individual patient PHI alerts under `alert.read`. | **Remove** `alert.read` from `organization_administrator`; allow `organization.manage` on `organization.py:92` for aggregate counts only. | Code: `organization.py` (1 condition). Migration: delete `(organization_administrator, alert.read)`. |
| **D2**: `organization_administrator` + `patient.read` | Granted (`0003`) | Unlocks 40 clinical PHI endpoints (`patients`, `clinical`, `medications`, `monitoring`, `reconciliation`). Not required by `/settings` or `approve_org_access_request` (`roles.py:259`). | **Remove** `patient.read` (and `patient.create`, `patient.update`, `assessment.*`, `alert.review`, `prescription.*`, `medication.identity.resolve`, `document.*`) from `organization_administrator`. | Code: none. Migration: delete 13 clinical grants from `organization_administrator`. |
| **D3**: `governance_reviewer` + `governance.manage` | `governance_reviewer` holds `organization.manage` (`0028:53`) | 15 governance routes (`medication_intelligence.py` ×11, `clinical_intelligence.py` ×3, `catalogue.py:159` ×1) share `organization.manage` with org overview & escalation supervisor override (`alerts.py:386`). | **Create `governance.manage`**; grant to `governance_reviewer` + `platform_administrator`; update 15 governance routes; **remove** `organization.manage` from `governance_reviewer`. | Code: 15 route decorators + `catalogue.py` metadata. Migration: insert `governance.manage`, swap `role_permissions`. |
| **D4**: `pharmacist` `document.read`; `intake_staff` `document.read` + `document.upload` | Both missing in live DB (`0028`) | `documents.py:50,61` and `prescriptions.py:50,88,98,109,136` require `document.read`; `documents.py:22` and `prescriptions.py:67` require `document.upload`. All enforce `require_patient_access` + `bind_rls_context`. | **Grant** `document.read` to `pharmacist`; **grant** `document.read` + `document.upload` to `intake_staff`. | Code: none. Migration: insert 3 `role_permissions` rows. |
| **D5**: `pharmacist` `patient.update` vs `prescription.reconcile` | `pharmacist` holds `patient.update` (`0028:28`) | `clinical.py` uses `patient.update` for diagnoses/allergies/observations. Only `prescriptions.py:167` (`enqueue_prescription_resolution`) uses `patient.update` in Rx workflow. | **Update** `prescriptions.py:167` to `require_any_permission("prescription.reconcile", "prescription.review")`; **remove** `patient.update` from `pharmacist`. | Code: `prescriptions.py:167–172`. Migration: delete `(pharmacist, patient.update)`. |

---

## 3. Complete Nine-Role Current vs Proposed Matrix (25 Permissions)

*(Current live PostgreSQL counts -> Proposed counts)*

| Role | Current Live Grants | Proposed Grants | Exact Delta |
| --- | --- | --- | --- |
| **`patient`** | 3 (`patient.own.*`) | **3** | No change |
| **`intake_staff`** | 3 (`patient.read`, `patient.create`, `dashboard.read`) | **5** | `+document.read`, `+document.upload` |
| **`auditor`** | 5 (`patient.read`, `assessment.read`, `alert.read`, `dashboard.read`, `audit.read`) | **5** | No change |
| **`governance_reviewer`** | 6 (`patient.read`, `assessment.read`, `alert.read`, `dashboard.read`, `audit.read`, `organization.manage`) | **6** | `-organization.manage`, `+governance.manage` |
| **`reviewer`** | 9 (`patient.read`, `assessment.read`, `alert.read`, `alert.review`, `dashboard.read`, `audit.read`, `document.read`, `prescription.review`, `prescription.reconcile`) | **9** | No change |
| **`pharmacist`** | 12 (missing `document.read`, includes `patient.update`) | **12** | `+document.read`, `-patient.update` |
| **`clinician`** | 15 (`patient.*`, `assessment.*`, `alert.*`, `dashboard.read`, `document.*`, `prescription.*`, `medication.identity.resolve`) | **15** | No change (`catalogue.py` synced to include `alert.review`) |
| **`organization_administrator`** | 20 (`PERMISSIONS - {"platform.manage"}`) | **6** (`organization.manage`, `membership.read`, `membership.role.assign`, `membership.manage`, `audit.read`, `dashboard.read`) | `-14` clinical/PHI/document grants (`alert.read`, `alert.review`, `patient.*`, `assessment.*`, `document.*`, `prescription.*`, `medication.identity.resolve`) |
| **`platform_administrator`** | 19 (missing `document.read`, `document.upload`, `governance.manage`) | **22** (all non-`patient.own.*` permissions) | `+document.read`, `+document.upload`, `+governance.manage` |

---

## 4. Governance Separation Verification

- **15 Governance Endpoints Moving to `governance.manage`**:
  - `catalogue.py:159` (`POST /medications/governance/versions/{version_id}/publish`)
  - `clinical_intelligence.py:85` (`POST /clinical/demo-seed`), `:111` (`POST /clinical/evidence/{id}/approve`), `:131` (`POST /clinical/evidence/{id}/retire`)
  - `medication_intelligence.py:253` (`post_register_evidence_source`), `:287` (`post_review_evidence_source`), `:362` (`post_approve_feedback`), `:388` (`post_dispute_feedback`), `:414` (`get_export_feedback_dataset`), `:450` (`post_register_model`), `:485` (`post_evaluate_model`), `:509` (`post_submit_model`), `:530` (`post_approve_model`), `:551` (`post_deploy_model`), `:570` (`post_rollback_model`)
- **Remaining `organization.manage` Uses**:
  - `organization.py:36` (`GET /organization/overview`)
  - `alerts.py:386` (escalation supervisor override — still requires `assessment.run` on line `371`, so an org admin without clinical authority cannot respond to clinical escalations).

---

## 5. Safe Migration & Rollback Plan (for Group B5B)

1. **Idempotent Deterministic Migration (`0037_phase4_3_b5_rbac_reconciliation.py`)**:
   - Uses `_id("permission", "governance.manage")` and `_id("role", role_name)` (matching `0003`–`0034`).
   - Inserts `governance.manage` if not present in `permissions`.
   - Inserts missing `(role_id, permission_id)` pairs using `WHERE NOT EXISTS` / set difference against live DB rows.
   - Deletes only the exact revoked `(role_id, permission_id)` pairs (`organization_administrator` clinical grants, `governance_reviewer` `organization.manage`, `pharmacist` `patient.update`).
   - **Never** modifies `organization_memberships`, `roles` rows, or `patient_user_links`.
2. **Symmetric `downgrade()`**:
   - Re-inserts the exact removed `(role_id, permission_id)` pairs and removes the newly added `(role_id, permission_id)` pairs + `governance.manage` permission row.
3. **Deployment Order**:
   - Deploy backend code changes (`organization.py`, `prescriptions.py`, 15 governance endpoints, `catalogue.py`) + Alembic migration `0037` together, then run `test_phase_4_20_release_hardening.py` (with updated fixture seeding `medication.identity.resolve`) and the full PostgreSQL RLS suite.

---

## 6. Group B5C Regression Test Plan

- Verify all **9 roles** via `GET /roles/catalogue/{role_key}/permissions` (live PostgreSQL `role_permissions`).
- Verify `organization_administrator` receives `200` on `GET /organization/overview` (with aggregate counts) and `/roles/*`, and `403` on `/patients/*`, `/assessments/*`, `/alerts`, `/clinical/evidence/*`, and `/medications/governance/*`.
- Verify `governance_reviewer` receives `200` on `/clinical/evidence/*/approve` and `/medications/governance/versions/*/publish`, and `403` on `/organization/overview` and `/roles/*`.
- Verify `pharmacist` receives `200` on `GET /patients/{id}/documents` + `POST .../prescription-jobs/{job_id}/resolve`, and `403` on `POST /patients/{id}/conditions` (`patient.update`).
- Verify `intake_staff` receives `201` on `POST /patients/{id}/documents` and `403` on `assessment.run` / `prescription.verify`.
- Verify `patient` portal (`patient.own.*`) and live PostgreSQL `NOBYPASSRLS` cross-tenant isolation remain intact.

---

## 7. Tracker Note & Outstanding Decisions Requiring Explicit Approval

- **Group B4 Tracker Status**: **Completed — reported tests passed** (`npm run typecheck`, `npm run build` with `17/17` static pages + dynamic routes, and `pytest tests/integration/test_phase4_3_group_b3b_permission_intelligence.py -q` `3 passed`).
- **Explicit Sign-Off Needed Before Group B5B**:
  1. Approve **D1–D5** as validated above (specifically removing `alert.read` & `patient.read` from `organization_administrator`, introducing `governance.manage` for `governance_reviewer` + `platform_administrator`, granting `document.read` to `pharmacist` & `document.read`/`document.upload` to `intake_staff`, and moving `prescriptions.py:167` off `patient.update` so `patient.update` is removed from `pharmacist`).
  2. Confirm whether `organization_administrator` should **not** hold `governance.manage` (recommended strict separation of duties) or should also hold it.
