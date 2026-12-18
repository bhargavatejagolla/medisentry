# Phase 4.4 Group A — Four-Portal Architecture & Integration Inventory

**Baseline**: Working tree through Phase 4.3 (`40a804f`) + Phase 4.4 E2E tests.

## 1. Portal Routes, Frontend Pages & Backend Endpoints

| Portal | Frontend Route & File | Primary API Clients | Backend Routers & Key Endpoints | Required Permissions |
| --- | --- | --- | --- | --- |
| **Administrator** | `/settings` (`frontend/app/settings/page.tsx`, `frontend/components/settings/permission-inspector.tsx`) | `organizationApi`, `permissionIntelligenceApi`, `apiRequest` | `organization.py` (`GET /organization/overview`), `roles.py` (`/roles/catalogue`, `/roles/catalogue/{key}/permissions`, `/roles/directory`, `/roles/members*`, `/roles/access-requests*`), `audit.py` (`/audit/events`) | `organization.manage`, `membership.read`, `membership.role.assign`, `audit.read` |
| **Clinician** | `/clinical`, `/patients`, `/patients/[id]`, `/assessments/[id]`, `/alerts/[id]`, `/workqueue` (`frontend/app/clinical/page.tsx`) | `api`, `pharmacyApi` | `patients.py`, `clinical.py`, `assessments.py` (`POST /assessments/patients/{id}`), `alerts.py` (`POST /alerts/escalations/{id}/respond`), `workqueue.py` | `patient.read`, `patient.create`, `patient.update`, `assessment.run`, `alert.read`, `alert.review` |
| **Pharmacist** | `/pharmacy`, `/pharmacy/patients/[id]`, `/pharmacy/patients/[id]/prescriptions/[jobId]/review`, `/medications` (`frontend/app/pharmacy/page.tsx`) | `pharmacyApi`, `api` | `pharmacy.py` (`/pharmacy/summary`, `/prescription-queue`, `/unresolved-identities`, `/escalations`, `/patients/{id}/context`), `prescriptions.py`, `reconciliation.py`, `catalogue.py`, `alerts.py` (`POST /alerts/{id}/escalations`) | `prescription.review`, `prescription.verify`, `prescription.reconcile`, `medication.identity.resolve`, `document.read`, `alert.review` |
| **Patient** | `/portal` (`frontend/app/portal/page.tsx`, `patient-health-records.tsx`, `patient-prescription-workspace.tsx`) | `apiRequest(..., { organizationOptional: true })` | `portal.py` (`/portal/me`, `/portal/organizations`, `/portal/access-requests`, `/portal/patients/{id}`, `/health-context*`, `/documents`, `/corrections`), `auth.py` (`/auth/me`) | `PatientUserLinkRow` (`verification_status == "verified"`, `revoked_at IS NULL`) + `patient.own.*` |

## 2. Navigation & Organization Context Isolation

- `frontend/lib/navigation.ts` gates sidebar entries by `requiredAnyPermissions` so least-privilege admins do not see clinical/patient/pharmacy tabs and patients only see `/portal`.
- `frontend/components/layout/app-shell.tsx:260` keys the main workspace by `key={activeOrganizationId ?? "no-org"}`, forcing clean remount on organization switch.
- `frontend/lib/api.ts:85` enforces `X-Organization-ID` on all non-`/portal/` routes while allowing organization-free self-service onboarding on `/portal/*`.

## 3. Inventory Findings

- No disconnected mock pages or hardcoded fake counts were found in `/settings`, `/clinical`, `/pharmacy`, or `/portal`.
- All four portals operate against persisted PostgreSQL models (`OrganizationRow`, `OrganizationMembershipRow`, `PatientRow`, `PatientUserLinkRow`, `PatientDocumentRow`, `PrescriptionProcessingJobRow`, `AssessmentRow`, `AlertRow`, `ClinicalEscalationRow`, `AuditEventRow`).
