# Phase 10.5 — Three-Role RBAC & Identity Architecture Design

## 1. Current Identity Model Inspection (`backend/app/db/models/identity.py`)
- `ProfileRow` maps 1:1 to Supabase `auth.users(id)`.
- `OrganizationMembershipRow` has `UniqueConstraint("organization_id", "user_id", name="uq_org_membership_user")` and a single `role_id` FK.
  - **Finding**: Currently one user holds **one role per organization**, which cleanly supports a primary role (`clinician` or `pharmacist`) per hospital without schema churn.
- `PatientAccessRow` grants per-patient `read`, `write`, or `care_lead` access within an organization.
- **Gap**: There is **no `patient_user_links` table** yet to bind a Patient-role Supabase account strictly to their own `PatientRow`.

## 2. Target Three-Role Model + Restricted Operational Permissions

| Role / Category | Scope & Boundary | Target Permissions | Restricted / Denied Actions |
| :--- | :--- | :--- | :--- |
| **Role 1: Patient** *(New)* | Linked strictly to own `PatientRow` via `patient_user_links` (`status = 'verified'`). **Never** receives org-wide `patient.read`. | `patient.own.read`, `patient.own.document.upload`, `patient.own.correction.request` | Cannot view other patients, cannot verify OCR candidates, cannot resolve alerts, cannot access staff routes (`/patients`, `/workqueue`, `/settings`). |
| **Role 2: Pharmacist** *(Exists in `0028`)* | Organization membership + explicit `PatientAccessRow` (or assigned review task). | `patient.read`, `patient.update`, `assessment.preview`, `assessment.read`, `alert.read`, `alert.review`, `dashboard.read`, `audit.read` | Cannot create/delete patients (`patient.create`), cannot manage staff (`membership.role.assign`), cannot deploy models (`organization.manage`). |
| **Role 3: Clinician** *(Exists in `0003` + `0028`)* | Organization membership + explicit `PatientAccessRow`. | `patient.read`, `patient.create`, `patient.update`, `assessment.preview`, `assessment.run`, `assessment.read`, `alert.read`, `alert.review`, `dashboard.read` | Cannot manage staff (`membership.role.assign`) or deploy ML models (`organization.manage`). |
| **Restricted Operational: `organization_administrator` / `governance_reviewer` / `auditor`** | Admin/governance/audit capabilities remain restricted backend permissions, not extra clinical portals. | `membership.*`, `organization.manage`, `audit.read` | Cannot read clinical charts without explicit `PatientAccessRow`. |

## 3. Smallest Safe Schema Addition for Role 1 (Patient)
Add one table in a future migration:
- `patient_user_links(id, organization_id, patient_id, user_id, verification_status, verified_by, verified_at, revoked_at)` with `UniqueConstraint("patient_id", "user_id")` and PostgreSQL RLS enforcing `user_id::text = medisentry_current_user_id()::text AND revoked_at IS NULL`.
- Backend dependency `require_linked_patient_access(patient_id)` verifies the active link and rejects any attempt to tamper with `patient_id` in the URL/body (`403` / `404`).
