# Phase 4.3 Group B3A-S — Least-Privilege RBAC Policy Review & Role Boundary Design

**Status**: Read-only policy review & boundary design. **No live database grants, migrations, or production code were modified in this group.**  
**Runtime Authority Confirmed**: `load_authorization_context()` (`backend/app/authorization/permissions.py:61–96`) loads effective permissions exclusively from PostgreSQL (`organization_memberships` -> `roles` -> `role_permissions` -> `permissions`).

---

## 1. Executive Summary

- **Core Problem**: `organization_administrator` currently holds 20 of 24 permissions (every permission except `platform.manage` and `patient.own.*`), granting administrative accounts clinical execution and verification authority (`assessment.run`, `prescription.verify`, `medication.identity.resolve`, `alert.review`, `patient.update`). Meanwhile, `governance_reviewer` holds `organization.manage` (`0028:53`), mixing clinical evidence/ML governance with organization settings and escalation supervisor overrides.
- **Proposed Policy**:
  1. Restrict `organization_administrator` to **organization, membership, audit, and operational overview** (`organization.manage`, `membership.read`, `membership.role.assign`, `membership.manage`, `audit.read`, `dashboard.read`, plus optional `alert.read` pending D1). Remove all 12–13 clinical execution, verification, prescription, and clinical-record write grants.
  2. Introduce a dedicated **`governance.manage`** (or **`governance.approve`**) permission for clinical evidence, catalogue version publishing, and ML feedback approval, so `governance_reviewer` no longer needs `organization.manage`.
  3. Grant `pharmacist` `document.read` (already in `catalogue.py`, missing in live DB `0028`) and grant `intake_staff` `document.read` + `document.upload` (matching its role description).
  4. Keep `patient` self-service strictly separated via `patient.own.*` + `PatientUserLinkRow`.

---

## 2. Current Live Role Permission Matrix (PostgreSQL `role_permissions`)

| Role | Live Grants (Count) | Assignable (`role_service.py`) | Reserved | Clinical Write / Verify? |
| --- | --- | --- | --- | --- |
| `organization_administrator` | 20 (`PERMISSIONS - {"platform.manage"}`) | No | Yes | **Yes (Excessive)** |
| `platform_administrator` | 19 (missing `document.read`, `document.upload`, `patient.own.*`) | No | Yes | Yes (legacy seed) |
| `clinician` | 15 (`patient.*`, `assessment.*`, `alert.*`, `dashboard.read`, `document.*`, `prescription.*`, `medication.identity.resolve`) | Yes | No | Yes (Authorized) |
| `pharmacist` | 12 (missing `document.read`) | Yes | No | Yes (Rx/Identity/Alert) |
| `reviewer` | 9 (`patient.read`, `assessment.read`, `alert.read`, `alert.review`, `dashboard.read`, `audit.read`, `document.read`, `prescription.review`, `prescription.reconcile`) | Yes | No | Review/Reconcile only |
| `governance_reviewer` | 6 (`patient.read`, `assessment.read`, `alert.read`, `dashboard.read`, `audit.read`, `organization.manage`) | Yes | No | No (but holds `organization.manage`) |
| `auditor` | 5 (`patient.read`, `assessment.read`, `alert.read`, `dashboard.read`, `audit.read`) | Yes | No | No (Read-only) |
| `intake_staff` | 3 (`patient.read`, `patient.create`, `dashboard.read`) | Yes | No | Patient registration only |
| `patient` | 3 (`patient.own.read`, `patient.own.document.upload`, `patient.own.correction.request`) | No | Yes (Portal) | Self-service only |

---

## 3. Nine-Role Responsibility & Boundary Definitions

1. **`patient`** *(Reserved / Portal-Link Identity)*: Accesses only own verified health profile, consolidated medication history, prescription uploads, and correction requests via `PatientUserLinkRow` + `patient.own.*`. Never receives staff permissions.
2. **`clinician`** *(Assignable — Primary Clinical)*: Primary clinical decision-maker; creates/updates patient clinical context, runs safety assessments (`assessment.run`), resolves/dismisses alerts (`alert.review` + `assessment.run`), responds to pharmacist escalations, and verifies prescriptions/identities when clinically appropriate.
3. **`pharmacist`** *(Assignable — Primary Pharmacy)*: Medication identity & reconciliation specialist; reviews OCR drafts (`prescription.review`), confirms canonical drug identities (`medication.identity.resolve`), reconciles multi-doctor lists (`prescription.reconcile`), verifies prescriptions (`prescription.verify`), reads source Rx documents (`document.read`), and triages/escalates alerts (`alert.review`, cannot final-resolve/dismiss without `assessment.run`).
4. **`reviewer`** *(Assignable — Specialized Safety Reviewer)*: Reviews safety alerts (`alert.review`, triage/escalate only), prescription drafts (`prescription.review`), and reconciliation analyses (`prescription.reconcile`) without modifying patient records (`patient.update`) or performing final clinical verification (`prescription.verify`, `assessment.run`).
5. **`intake_staff`** *(Assignable — Specialized Intake)*: Registers new patients (`patient.create`), views demographics (`patient.read`), and uploads/views intake prescriptions (`document.upload`, `document.read`). Cannot verify prescriptions, resolve identities, review alerts, or run clinical assessments.
6. **`governance_reviewer`** *(Assignable — Specialized Governance)*: Reviews/approves clinical evidence sources, evidence records, catalogue versions, and ML feedback datasets (`governance.manage` proposed), and reads audit/safety summaries (`audit.read`, `alert.read`, `assessment.read`, `patient.read`). Should **not** hold `organization.manage`.
7. **`auditor`** *(Assignable — Read-Only Compliance)*: Strictly read-only inspection of audit trails (`audit.read`), assessments (`assessment.read`), alerts (`alert.read`), patient records (`patient.read`), and dashboards (`dashboard.read`). Zero write, approval, or membership permissions.
8. **`organization_administrator`** *(Reserved — Organization Ops)*: Manages organization settings (`organization.manage`), staff memberships (`membership.manage`, `membership.role.assign`, `membership.read`), access-request lifecycle, and audit/overview visibility (`audit.read`, `dashboard.read`). Does **not** automatically receive clinical execution or verification authority.
9. **`platform_administrator`** *(Reserved — Platform Operator)*: Separately provisioned platform-level operator (`platform.manage`); never assignable inside organization `/settings`.

---

## 4. Excessive Privilege & Separation-of-Duties (SoD) Analysis

### A. `organization_administrator` (Critical/High)
- **Current**: 20 permissions (`PERMISSIONS - {"platform.manage"}`).
- **Why excessive**: An IT/HR/hospital administrator can run clinical assessments (`assessment.run`), verify prescriptions (`prescription.verify`), confirm drug identities (`medication.identity.resolve`), resolve clinical alerts (`alert.review`), and mutate clinical diagnoses/eGFR (`patient.update`) without clinical licensure.
- **Proposed Retained Set (6–7 permissions)**: `organization.manage`, `membership.read`, `membership.role.assign`, `membership.manage`, `audit.read`, `dashboard.read`, *(and `alert.read` only if required for non-PHI overview counts; see Decision D1)*.
- **Proposed Removed Set (13 permissions)**: `assessment.preview`, `assessment.run`, `assessment.read`, `alert.review`, `prescription.review`, `prescription.verify`, `prescription.reconcile`, `medication.identity.resolve`, `patient.create`, `patient.update`, `document.read`, `document.upload`, `patient.read` *(unless patient-link approval requires `patient.read`; see Decision D2)*.

### B. `governance_reviewer` Holding `organization.manage` (High)
- **Consequences Observed in Source**:
  - `alerts.py:386`: Grants `is_supervisor = True` on `POST /alerts/escalations/{id}/respond` (though still gated by `assessment.run` on line 371).
  - `organization.py:36`: Grants access to `GET /organization/overview` (intended for org admins/membership readers).
  - `catalogue.py:159`, `clinical_intelligence.py:85,111,131`, `medication_intelligence.py:248..558`: Conflates org administration with clinical evidence/ML governance.
- **Recommendation**: Introduce **`governance.manage`** (`"Review, approve, and retire clinical evidence, catalogue versions, and intelligence governance artifacts."`) and assign it to `governance_reviewer` (and `platform_administrator`, optionally `organization_administrator` only if policy requires), removing `organization.manage` from `governance_reviewer`.

### C. Dangerous Separation-of-Duties Combinations
1. **Prescription Verification + Org Administration**: An admin who can both assign roles and verify prescriptions could bypass peer review. Removing `prescription.verify`, `medication.identity.resolve`, and `assessment.run` from `organization_administrator` eliminates this.
2. **Governance Approval + Org Settings/Membership Control**: Splitting `governance.manage` from `organization.manage` prevents a clinical evidence reviewer from administering organization settings or acting as an escalation supervisor.
3. **Clinical Assessment vs Alert Resolution**: Already enforced cleanly in `alerts.py:64` (`resolve`/`dismiss` require `assessment.run` in addition to `alert.review`, separating pharmacist triage from clinician resolution).
4. **Membership Admin vs Platform Admin**: Enforced by `ASSIGNABLE_ROLE_KEYS` excluding `organization_administrator`, `platform_administrator`, and `patient`.

---

## 5. Review of Group B3A-R Permission Mappings

| Endpoint | B3A-R Mapping | Least-Privilege Assessment |
| --- | --- | --- |
| `POST /medications/aliases/suggestions/{id}/approve` | `medication.identity.resolve` | **Sufficiently narrow**. Only `pharmacist` and `clinician` (plus admins until B5) hold it. |
| `POST /medications/aliases/suggestions/{id}/reject` | `medication.identity.resolve` | **Sufficiently narrow**. Matches alias promotion authority. |
| `POST /clinical/evidence/{id}/approve` | `organization.manage` | **Temporary parity** with `retire_evidence` (`clinical_intelligence.py:131`). **Recommended B5 upgrade**: move both `approve_evidence` and `retire_evidence` (plus `publish_version` and `post_approve_feedback`) to **`governance.manage`**. |
| `POST /medications/intelligence/feedback` | `medication.identity.resolve` \| `prescription.review` | **Sufficiently narrow**. Allows `pharmacist`, `clinician`, and `reviewer` to submit draft feedback while requiring governance approval separately. |

---

## 6. Proposed Least-Privilege Matrix (9 Roles × 24 Existing + 1 Proposed Permission)

Legend: **R** = Required, **O** = Optional (Policy Decision), **—** = Not Allowed, **P** = Protected/Sensitive.

| Permission | Category / Risk / Action | `patient` | `intake_staff` | `auditor` | `reviewer` | `pharmacist` | `clinician` | `governance_reviewer` | `org_admin` | `platform_admin` |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `patient.own.read` | Self-Service · Sensitive · Read (P) | **R** | — | — | — | — | — | — | — | — |
| `patient.own.document.upload` | Self-Service · Standard · Write | **R** | — | — | — | — | — | — | — | — |
| `patient.own.correction.request` | Self-Service · Standard · Write | **R** | — | — | — | — | — | — | — | — |
| `patient.read` | Patient · Sensitive · Read (P) | — | **R** | **R** | **R** | **R** | **R** | **R** | **O** | **R** |
| `patient.create` | Patient · Sensitive · Write (P) | — | **R** | — | — | — | **R** | — | — | **R** |
| `patient.update` | Patient · Clinical Write · Write (P) | — | — | — | — | **O** | **R** | — | — | **R** |
| `document.read` | Documents · Sensitive · Read (P) | — | **R** | — | **R** | **R** | **R** | — | — | **R** |
| `document.upload` | Documents · Sensitive · Write (P) | — | **R** | — | — | — | **R** | — | — | **R** |
| `assessment.preview` | Clinical · Standard · Exec | — | — | — | — | **R** | **R** | — | — | **R** |
| `assessment.read` | Clinical · Sensitive · Read (P) | — | — | **R** | **R** | **R** | **R** | **R** | — | **R** |
| `assessment.run` | Clinical · **Verification** · Exec (P) | — | — | — | — | — | **R** | — | — | **R** |
| `alert.read` | Safety · Sensitive · Read (P) | — | — | **R** | **R** | **R** | **R** | **R** | **O** | **R** |
| `alert.review` | Safety · **Verification** · Approve (P) | — | — | — | **R** | **R** | **R** | — | — | **R** |
| `prescription.review` | Rx · Sensitive · Write (P) | — | — | — | **R** | **R** | **R** | — | — | **R** |
| `prescription.reconcile` | Rx · **Verification** · Exec (P) | — | — | — | **R** | **R** | **R** | — | — | **R** |
| `prescription.verify` | Rx · **Verification** · Approve (P) | — | — | — | — | **R** | **R** | — | — | **R** |
| `medication.identity.resolve` | Identity · **Verification** · Approve (P) | — | — | — | — | **R** | **R** | — | — | **R** |
| `dashboard.read` | Ops · Standard · Read | — | **R** | **R** | **R** | **R** | **R** | **R** | **R** | **R** |
| `audit.read` | Audit · Sensitive · Read (P) | — | — | **R** | **R** | **R** | — | **R** | **R** | **R** |
| `membership.read` | Membership · Privileged · Read (P) | — | — | — | — | — | — | — | **R** | **R** |
| `membership.role.assign` | Membership · **Privileged Admin** · Write (P) | — | — | — | — | — | — | — | **R** | **R** |
| `membership.manage` | Membership · **Privileged Admin** · Write (P) | — | — | — | — | — | — | — | **R** | **R** |
| `organization.manage` | Org Admin · **Privileged Admin** · Write (P) | — | — | — | — | — | — | — *(remove)* | **R** | **R** |
| `governance.manage` *(Proposed)* | Governance · **Privileged** · Approve (P) | — | — | — | — | — | — | **R** | **O** | **R** |
| `platform.manage` | Platform · **Reserved** · Admin (P) | — | — | — | — | — | — | — | — | **R** |

---

## 7. Regression Test Fixture Finding (`test_phase_4_20_release_hardening.py`)

- **Failing Case**: `test_phase_4_20_e2e_workflow_rbac_failure_and_latency` at line 200 (`POST /medications/reviews` returned `403`, expected `400`).
- **Root Cause**: The test fixture (`lines 65–78`) only seeds `patient.read`, `patient.write`, and `organization.manage`, whereas `POST /medications/reviews` requires `medication.identity.resolve` or `prescription.review`.
- **Minimal Proposed Fix**: Update the test fixture to seed `medication.identity.resolve` (instead of obsolete `patient.write`) for `r_admin` and `r_clin`. Do **not** weaken production endpoint permissions.

---

## 8. Recommended Sequence & Policy Decisions Requiring Human Approval

### Recommended Sequence
1. **Group B3B**: Implement read-only `GET /roles/catalogue/{role_key}/permissions` reading live PostgreSQL `role_permissions` + canonical permission metadata (`category`, `risk_level`, `protected`).
2. **Group B4**: Build `/settings` Permission Inspector & Role Comparison UI.
3. **Group B5**: Apply approved Alembic migration + sync `catalogue.py` + update `test_phase_4_20_release_hardening.py` fixture.

### Policy Decisions Requiring Explicit Approval Before Group B5
1. **D1 (`organization_administrator` + `alert.read`)**: Retain `alert.read` on `organization_administrator` so `/organization/overview` shows non-PHI alert/escalation counts, OR allow `organization.manage` to read aggregate counts in `organization.py` without `alert.read`?
2. **D2 (`organization_administrator` + `patient.read`)**: Remove `patient.read` from `organization_administrator` (strictest least-privilege), OR retain it for Phase 4.4 patient-link identity verification?
3. **D3 (`governance.manage` permission)**: Approve creating dedicated `governance.manage` for evidence/catalogue/ML-feedback approvals and removing `organization.manage` from `governance_reviewer`?
4. **D4 (`pharmacist` + `intake_staff` document access)**: Approve granting `document.read` to `pharmacist` and `document.read` + `document.upload` to `intake_staff` in PostgreSQL?
5. **D5 (`pharmacist` + `patient.update`)**: Keep `patient.update` on `pharmacist` (needed for medication reconciliation / clinical context updates) or scope reconciliation endpoints exclusively to `prescription.reconcile`?
