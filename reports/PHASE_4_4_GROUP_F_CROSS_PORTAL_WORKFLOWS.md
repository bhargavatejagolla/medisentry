# Phase 4.4 Group F — Cross-Portal End-to-End Workflows

**Test File**: `backend/tests/integration/test_phase4_4_four_portal_e2e.py`

## Verified End-to-End Workflows

1. **Workflow 1 — Patient -> Pharmacist**:
   - Patient uploads `rx_slip.png` via `POST /portal/patients/{id}/documents` -> persists `PatientDocumentRow` + `PrescriptionProcessingJobRow`.
   - Patient submits allergy via `POST /portal/patients/{id}/health-context/allergies` -> persists with `verification_status == "unconfirmed"`.
   - Pharmacist queries `GET /pharmacy/prescription-queue` and `GET /pharmacy/patients/{id}/context` -> receives the persisted job and patient context.
2. **Workflow 2 — Pharmacist -> Clinician**:
   - Clinician runs `POST /assessments/patients/{id}` -> persists `AssessmentRow` + `AlertRow` (eGFR 28 + Metformin).
   - Pharmacist escalates via `POST /alerts/{alert_id}/escalations` assigned to clinician.
   - Clinician queries `GET /pharmacy/escalations?status=active`, acknowledges (`expected_version=1`), and responds (`expected_version=2`).
   - Pharmacist queries `GET /pharmacy/escalations` -> sees identical `status == "responded"`.
3. **Workflow 3 — Clinician -> Patient**:
   - Patient calls `GET /portal/patients/{id}` -> receives `safeguard_notice` and patient-safe contract; internal `reasoning_json` and `patient_context_json` are absent.
4. **Workflow 4 — Administrator Oversight**:
   - `organization_administrator` calls `GET /organization/overview` -> observes persisted `memberships.active == 3` and `operations.active_escalations == 1`.
   - Admin suspends pharmacist via `PATCH /roles/members/{pharm_uid}/status` -> pharmacist immediately receives `403` on `/pharmacy/prescription-queue`.
5. **Workflow 5 — Organization Isolation (Live Supabase PostgreSQL `NOBYPASSRLS`)**:
   - Executed under ephemeral `NOLOGIN NOBYPASSRLS` role (`SET LOCAL ROLE`) in an uncommitted transaction (`trans.rollback()`).
   - Verified Org A cannot read Org B's `patients`, `audit_events`, or `organization_memberships`.
