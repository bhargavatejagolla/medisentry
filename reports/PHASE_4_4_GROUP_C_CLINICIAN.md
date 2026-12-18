# Phase 4.4 Group C — Clinician Portal Integration Audit

**Scope**: `/clinical` (`frontend/app/clinical/page.tsx`), `/patients/[id]`, `/assessments/[id]`, `/alerts/[id]` + `patients.py`, `clinical.py`, `assessments.py`, `alerts.py`.

## Verified Capabilities

1. **Authorized Patient Registry & Context**: `GET /patients` and `GET /patients/{id}` enforce `patient.read`, `require_patient_access`, and `bind_rls_context`.
2. **Clinical Safety Assessments**: `POST /assessments/patients/{patient_id}` (`assessment.run`) persists `AssessmentRow`, `AssessmentMedicationSnapshotRow`, and `AlertRow` using persisted patient context (`age`, `egfr`, `pregnant`, diagnoses, medications).
3. **Unconfirmed vs Verified Provenance**: Patient-reported allergies/medications remain `unconfirmed` (`verification_status == "unconfirmed"`) until verified by authorized staff; clinical safeguard notices remain visible in both `/clinical` and `/portal`.
4. **Escalation Workflow & Assignment**: `GET /pharmacy/escalations?status=active` and `POST /alerts/escalations/{id}/respond` enforce `assessment.run`, `require_patient_access`, assigned-clinician / supervisor checks, optimistic locking (`expected_version`, `409` on stale/invalid transitions), and `idempotency_key` replay safety.
5. **Audit Provenance**: Assessments, alert reviews, and escalations record `AuditEventRow` and `AlertReviewRow` entries in PostgreSQL.
