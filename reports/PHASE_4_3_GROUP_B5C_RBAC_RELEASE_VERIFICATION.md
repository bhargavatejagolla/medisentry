# Phase 4.3 Group B5C — Full RBAC Regression & Release Verification

**Status**: Verification Complete (`25 passed, 0 failed, 0 skipped` in backend regression; `mypy` 0 errors; frontend `typecheck` + `next build` exited `0`).  
**Constraint Compliance**: No automatic live migration was applied; no commits/pushes were performed.

---

## 1. Final Nine-Role Permission Matrix (Post-`0037` Target State)

| Role | Assignable | Reserved | Final Grant Count | Effective Scope Summary |
| --- | --- | --- | --- | --- |
| `patient` | No | Yes (Portal) | **3** | `patient.own.read`, `patient.own.document.upload`, `patient.own.correction.request` |
| `intake_staff` | Yes | No | **5** | `patient.read`, `patient.create`, `dashboard.read`, `document.read`, `document.upload` |
| `auditor` | Yes | No | **5** | `patient.read`, `assessment.read`, `alert.read`, `dashboard.read`, `audit.read` |
| `governance_reviewer` | Yes | No | **6** | `patient.read`, `assessment.read`, `alert.read`, `dashboard.read`, `audit.read`, `governance.manage` |
| `reviewer` | Yes | No | **9** | `patient.read`, `assessment.read`, `alert.read`, `alert.review`, `dashboard.read`, `audit.read`, `document.read`, `prescription.review`, `prescription.reconcile` |
| `pharmacist` | Yes | No | **12** | `patient.read`, `assessment.preview`, `assessment.read`, `alert.read`, `alert.review`, `dashboard.read`, `audit.read`, `document.read`, `prescription.review`, `prescription.verify`, `prescription.reconcile`, `medication.identity.resolve` |
| `clinician` | Yes | No | **15** | `patient.*`, `assessment.*`, `alert.*`, `dashboard.read`, `document.*`, `prescription.*`, `medication.identity.resolve` |
| `organization_administrator` | No | Yes | **6** | `organization.manage`, `membership.read`, `membership.role.assign`, `membership.manage`, `audit.read`, `dashboard.read` |
| `platform_administrator` | No | Yes | **22** | All 22 non-`patient.own.*` permissions (`platform.manage`, `governance.manage`, `document.*`, etc.) |

---

## 2. API Enforcement Matrix (Key Remediated & Sensitive Routes)

| Route Group | Enforced Permission | Verified Authorized Roles | Verified Blocked (`403`) |
| --- | --- | --- | --- |
| `GET /organization/overview` | `organization.manage` \| `membership.read` | `organization_administrator` (gets non-PHI aggregate counts without `alert.read`) | `governance_reviewer`, `clinician`, `pharmacist`, `auditor`, `patient` |
| `GET /roles/directory` | `membership.role.assign` + `bind_rls_context` + org-scoped `EXISTS` | `organization_administrator` (org-scoped only) | Cross-org, `clinician`, `auditor`, `patient` |
| `GET /roles/catalogue/{role_key}/permissions` | `membership.read` + `platform.manage` guard for `platform_administrator` | `organization_administrator` (8 org/patient roles), `platform_administrator` (all 9) | `auditor`, `patient`, `organization_administrator` on `platform_administrator` |
| `POST /clinical/evidence/{id}/approve`, `retire`, `/demo-seed`, `POST /medications/governance/versions/{id}/publish`, 11 ML/evidence routes | `governance.manage` | `governance_reviewer`, `platform_administrator` | `organization_administrator`, `pharmacist`, `clinician`, `auditor` |
| `POST /medications/aliases/suggestions/{id}/approve`, `reject` | `medication.identity.resolve` | `pharmacist`, `clinician` | `reviewer`, `auditor`, `organization_administrator` |
| `POST /medications/intelligence/feedback` | `medication.identity.resolve` \| `prescription.review` | `pharmacist`, `clinician`, `reviewer` | `auditor`, `intake_staff` |
| `POST /patients/{id}/prescription-jobs/{job_id}/resolve` | `prescription.reconcile` \| `prescription.review` | `pharmacist`, `clinician`, `reviewer` | `intake_staff`, `auditor` |
| `GET /patients/{id}/documents`, `POST /patients/{id}/documents` | `document.read` / `document.upload` + `require_patient_access` | `pharmacist` (`read`), `intake_staff` (`read`/`upload`), `clinician` (`read`/`upload`) | `organization_administrator`, `auditor`, `intake_staff` on `/verification` |
| `GET /workqueue`, `GET /patients` | `alert.read` / `patient.read` | `clinician`, `pharmacist`, `reviewer`, `auditor` | `organization_administrator`, `patient` |

---

## 3. Migration Verification & Live Supabase Read-Only Preflight

- **Isolated DB Migration Test (`0037_phase4_3_b5_rbac_reconciliation.py`)**:
  - Verified `upgrade` -> `downgrade` -> `upgrade` in `test_phase4_3_group_b5b_rbac_reconciliation.py`, plus double-`upgrade` idempotency in `test_phase4_3_group_b5c_release_verification.py`.
  - Confirmed exact role counts, `governance.manage` creation, and exact restoration on `downgrade`.
- **Live Supabase Read-Only Preflight**:
  - `alembic_version`: **`0036_escalation_versioning`** (exact expected parent of `0037`).
  - `roles`: **9** rows; `permissions`: **24** rows; `governance.manage` present: **`False`**.
  - Live `role_permissions` counts: `{'auditor': 5, 'clinician': 15, 'governance_reviewer': 6, 'intake_staff': 3, 'organization_administrator': 20, 'patient': 3, 'pharmacist': 12, 'platform_administrator': 19, 'reviewer': 9}` — zero unexpected drift.

---

## 4. B3B, B4 & Cross-Tenant PostgreSQL RLS Results

- **B3B (`test_phase4_3_group_b3b_permission_intelligence.py`)**: Verified all 9 roles, dynamic DB grant reflection, unclassified DB permission visibility, `403` on `platform_administrator` without `platform.manage`, and live Supabase PostgreSQL `NOBYPASSRLS` inspection.
- **B4 (`frontend/components/settings/permission-inspector.tsx`, `frontend/app/settings/page.tsx`)**: Verified `tsc --noEmit` and `next build` (`17/17` static pages + dynamic routes) pass cleanly with zero hardcoded role permission arrays.
- **Cross-Tenant PostgreSQL `NOBYPASSRLS` RLS (`test_phase4_3_group_b2_directory_privacy.py`, `test_phase8_9_operational.py`)**: Verified under ephemeral `NOLOGIN NOBYPASSRLS` roles (`rolsuper=False`, `rolbypassrls=False`) that Org A cannot read Org B `patients`, `patient_documents`, `prescription_processing_jobs`, `organization_memberships`, `organization_access_requests`, or `profiles`.

---

## 5. Full Regression Test Output

- **Backend `mypy app`**: `Success: no issues found in 188 source files`.
- **Backend `pytest`** (13 integration test modules): **`25 passed, 0 failed, 0 skipped`** in `89.81s`:
  - `test_phase4_3_group_b5c_release_verification.py`
  - `test_phase4_3_group_b5b_rbac_reconciliation.py`
  - `test_phase_4_20_release_hardening.py`
  - `test_phase4_3_group_b3b_permission_intelligence.py`
  - `test_phase4_3_group_b3a_r_remediation.py`
  - `test_phase4_3_group_b2_directory_privacy.py`
  - `test_phase4_1_organization_overview.py`
  - `test_phase4_2_staff_and_access_requests.py`
  - `test_phase2_3_to_2_5_clinical_ops.py`
  - `test_phase2_pharmacist_command_center.py`
  - `test_phase10_6_three_role_rbac.py`
  - `test_phase10_10_unified_onboarding.py`
  - `test_phase8_9_operational.py`
- **Frontend**: `npm run typecheck` (`tsc --noEmit`) and `npm run build` (`next build`, `17/17` static pages + dynamic routes) exited `0`.

---

## 6. Known Limitations & Live Deployment Recommendation

1. **Live Supabase DB Still at `0036_escalation_versioning`**: Deploy the updated backend code together with `cd backend && .\.venv\Scripts\python.exe -m alembic upgrade head` during an authorized deployment window so live PostgreSQL receives `0037_phase4_3_b5_rbac` (matching the updated API routes and `catalogue.py`). Rollback command if needed: `alembic downgrade 0036_escalation_versioning`.
2. **Browser E2E**: No live Playwright browser run was executed against `/settings` for B4 UI in this task; frontend verification rests on TypeScript + production Next.js build + B3B backend API tests.

---

## 7. Phase 4.3 Completion Assessment

All Phase 4.3 acceptance criteria (Groups A, B1, B2, B3A, B3A-R, B3A-S, B3B, B4, B5A, B5B, B5C) have passed verification. **Phase 4.3 is ready to be marked Complete**, pending only authorized execution of `alembic upgrade head` (`0037`) on live Supabase during deployment before proceeding to **Phase 4.4**.
