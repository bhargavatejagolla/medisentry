# Phase 4.4 Group E — Patient Portal Integration Audit

**Scope**: `/portal` (`frontend/app/portal/page.tsx`, `patient-health-records.tsx`, `patient-prescription-workspace.tsx`) + `portal.py`, `auth.py`.

## Verified Capabilities

1. **Organization-Free Onboarding & Verified Links**: `/portal/me`, `/portal/organizations`, and `/portal/access-requests` operate with `{ organizationOptional: true }` so new patients can request linking before belonging to an organization.
2. **Ownership & Verification Enforcement**: `_require_verified_patient_link` in `portal.py` enforces `PatientUserLinkRow` with `verification_status == "verified"` and `revoked_at IS NULL`. Unverified/revoked links cannot access `/portal/patients/{id}`.
3. **Unconfirmed Self-Reported Data Separation**: Allergies, conditions, observations, and correction requests submitted via `/portal/patients/{id}/health-context/*` are persisted with `verification_status = "unconfirmed"` and kept visibly separate from clinically verified records.
4. **Prescription Uploads & Patient-Safe Safety Notices**: `POST /portal/patients/{id}/documents` creates persisted `PatientDocumentRow` + `PrescriptionProcessingJobRow` records; `GET /portal/patients/{id}` returns only patient-safe `reviewed_safety_notices` and `safeguard_notice` without internal clinician fields (`reasoning_json`, `patient_context_json`).
5. **Staff Isolation**: A patient-only account receives `403` on `/patients`, `/pharmacy/*`, `/clinical`, and `/roles/catalogue/*/permissions`.
