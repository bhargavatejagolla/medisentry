# MediSentry — Role & Permission Matrix

## 1. Existing Backend RBAC Catalogue (`0003_roles_permissions_catalogue.py`)
MediSentry already enforces **15 granular permissions** in FastAPI (`require_permission(...)`) and PostgreSQL RLS:
- Patient: `patient.read`, `patient.create`, `patient.update`
- Assessment: `assessment.preview`, `assessment.run`, `assessment.read`
- Alerts: `alert.read`, `alert.review`
- Workspace & Audit: `dashboard.read`, `audit.read`
- Administration: `membership.read`, `membership.role.assign`, `membership.manage`, `organization.manage`, `platform.manage`

## 2. Current vs. Target 5-Role Matrix

| Role | Current Backend Role | Current Granted Permissions | Target Responsibilities & Gaps |
| :--- | :--- | :--- | :--- |
| **Hospital Administrator** | `organization_administrator` (exists) | All permissions except `platform.manage` | Manages staff, roles, org settings, governance. **Gap**: Should not automatically access patient charts without explicit `PatientAccessRow` (already enforced by `patient_access_exists`, but `organization_administrator` currently holds `patient.read`/`patient.create` in `0003` — consider separating clinical vs admin permissions). |
| **Clinician / Physician** | `clinician` (exists) | `patient.read`, `patient.create`, `patient.update`, `assessment.preview`, `assessment.run`, `assessment.read`, `alert.read`, `dashboard.read` | Full patient care & safety assessment. **Gap**: Needs `alert.review` if clinicians acknowledge/resolve alerts on `/alerts/[id]`. |
| **Pharmacist / Medication Reviewer** | `reviewer` (exists, partial) | `patient.read`, `assessment.read`, `alert.read`, `alert.review`, `dashboard.read`, `audit.read` | Reviews alerts & audit history. **Gap**: Needs dedicated `pharmacist` role (or expanded `reviewer` permissions) for prescription draft verification (`patient.update` or a dedicated `prescription.verify` / `medication.reconcile` permission) without full patient deletion/creation rights. |
| **Medical Records / Intake Staff** | *Not yet seeded* | — | **Missing**: Needs a dedicated `intake_staff` role (`patient.read`, `patient.create`, `document.upload` / `prescription.intake`) without `alert.review` or `assessment.run`. |
| **Auditor / Governance Reviewer** | *Partially covered by `reviewer` / `organization_administrator`* | `audit.read`, `organization.manage` | **Gap**: Separate read-only `auditor` (`audit.read`, `assessment.read`, `alert.read`, `dashboard.read` — zero write permissions) from `governance_reviewer` (`evidence.manage`, `model.manage`, `audit.read`). |

## 3. Patient-Level Authorization & RLS Rules
- Organization membership + RBAC permission is **necessary but not sufficient** for clinical records.
- Accessing any patient, condition, observation, medication, document, prescription job, or alert additionally requires an active `PatientAccessRow` (`read`, `write`, `manage`) or `PatientCareTeamRow` assignment, enforced by both FastAPI and PostgreSQL `FORCE ROW LEVEL SECURITY`.
