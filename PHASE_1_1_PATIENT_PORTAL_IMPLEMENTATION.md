# MediSentry — Phase 1.1 Patient Portal Foundation

## Scope delivered in this working copy

### 1. New-patient onboarding no longer requires an active organization header
- Added an explicit `organizationOptional` option to the shared frontend API request helper.
- Restricted that option to `/portal/*` routes, preventing accidental use as a general organization-auth bypass.
- The request still requires a valid Supabase access token.
- The backend remains responsible for identity checks, verified patient-link checks, and patient-resource authorization.
- Portal requests omit `X-Organization-ID` when the user has no active organization.

### 2. Patient-only onboarding experience
- Removed clinician/pharmacist staff-role requests from the patient portal.
- Patient portal onboarding now submits only `patient_link` requests.
- Full name and date of birth are required to help the organization locate the correct record.
- Added an explicit empty state when there are no active organizations available.
- The portal continues to display request status and administrator review notes.

### 3. Patient-facing UI improvements
- Reworked the linked-patient hero into a patient-friendly welcome and verified-link status.
- Added live summary cards based only on persisted API response values: medication entries, prescription documents, and reviewed safety notices.
- Improved medication rows to display dose, frequency, source and readable status.
- Improved prescription status explanations for queued, processing, completed and failed jobs.
- Improved safety notice presentation with severity and review status.
- Kept the clinical safeguard notice visible; no result is presented as proof that a medication list is safe.

### 4. Patient-specific application shell
- Hid staff-oriented global patient/medication search from the patient portal.
- Hid the Ctrl/Cmd+K command palette on patient portal routes.
- Replaced the clinician decision-support badge with a patient-facing secure-space label.

## Existing backend workflows reused
The portal continues to use the existing authenticated backend routes:
- `GET /portal/me`
- `GET /portal/organizations`
- `GET /portal/access-requests`
- `POST /portal/access-requests`
- `GET /portal/patients/{patient_id}`
- `POST /portal/patients/{patient_id}/documents`
- `POST /portal/patients/{patient_id}/corrections`

The backend verifies the user identity and requires a verified, non-revoked `PatientUserLink` before returning patient data or accepting patient-specific document/correction submissions.

## Validation status

- Source-level review completed for changed files.
- Frontend typecheck could not be completed because this extracted workspace has no `node_modules` installed. The global TypeScript compiler reports missing React/Next/Zod dependencies, so resulting inferred-type errors are not a valid project typecheck.
- Backend patient workflow tests were attempted but could not be collected because the environment is missing the declared `jellyfish` dependency. No tests are claimed as passed.
- No live Supabase/database credentials were available, so account registration, organization selection, patient linking, OCR worker processing, and browser E2E flows still require local integration testing.

## Next subphases

1. Patient profile and demographic information with explicit field provenance.
2. Patient-reported allergies, conditions and health context, kept distinct from clinician-verified data.
3. Prescription OCR status and pharmacist verification lifecycle, including clear patient-safe explanations.
4. Medication history, patient correction requests and verified medication views.
5. Clinical notices, follow-up/reassessment visibility and secure care-team communication.
6. Consent, access history, account security and session management.
7. Responsive accessibility, error/empty/loading states and full cross-role E2E tests.

## Safety and data integrity rules
- Never fabricate medications, allergies, appointments, measurements or safety results.
- Patient-reported information must be labelled as patient-reported until reviewed.
- A patient must not receive clinician/pharmacist privileges from patient onboarding.
- Patient data is not exposed until a verified patient-record link exists.
- OCR output is a draft for staff verification, not a confirmed medication order.
- Preserve test fixtures and synthetic evaluation data; remove only explicitly identified demo records from live environments after backup and confirmation.
