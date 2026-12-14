# MediSentry — Phase 7.0: Longitudinal Intelligence Architecture Audit

**Baseline Inspected:** `6cfe585` (`origin/main`), Alembic head `0019_alert_assignments`  
**Audit Mode:** Read-only source inspection (no production code modified, no migrations applied, `backend/app/h4/` untouched).

---

## 1. Existing Architecture Inventory

### 1.1 Backend Models & Tables (`backend/app/db/models/`)
| Model | Table | Key Longitudinal / Provenance Columns |
|---|---|---|
| `PatientMedicationRow` | `patient_medications` | `patient_id`, `concept_id`, `source_id`, `original_name`, `strength`, `dose`, `route`, `frequency`, `status`, `medication_kind`, `start_date`, `end_date`, `effective_at`, `prescribed_by`, `recorded_by`, `verification_status`, `discontinued_at`, `discontinuation_reason`, `created_at`, `updated_at` |
| `MedicationChangeRow` | `medication_changes` | `patient_medication_id`, `reconciliation_session_id`, `change_type`, `previous_state_json`, `new_state_json`, `changed_by`, `effective_at`, `recorded_at` |
| `MedicationOrderRow` | `medication_orders` | `organization_id`, `patient_id`, `concept_id`, `encounter_id`, `prescribed_by`, `ordered_name`, `dose_instructions`, `status`, `created_at` |
| `MedicationAdministrationRow` | `medication_administrations` | `patient_id`, `order_id`, `concept_id`, `administered_by`, `administered_at`, `status`, `notes` |
| `AssessmentRow` | `assessments` | `patient_id`, `reconciliation_session_id`, `triggered_by`, `reference_version`, `completeness_status`, `summary_json`, `unresolved_json`, `polypharmacy_json`, `created_at` |
| `AssessmentMedicationSnapshotRow` | `assessment_medication_snapshots` | `assessment_id`, `patient_medication_id`, `original_name`, `resolved_med_id`, `match_confidence`, `status`, `snapshot_json`, `created_at` |
| `AlertRow` | `alerts` | `assessment_id`, `issue_type`, `severity`, `rule_id`, `reference_version`, `med_ids_json`, `med_names_json`, `uncertainty`, `patient_context_json`, `score`, `reasoning_json`, `review_status`, `assigned_to_user_id`, `version` |
| `ClinicalObservationRow` | `clinical_observations` | `organization_id`, `patient_id`, `encounter_id`, `observation_type`, `value_numeric`, `value_text`, `unit`, `observed_at`, `recorded_at`, `source`, `recorded_by`, `verification_status` |
| `PatientConditionRow` | `patient_conditions` | `patient_id`, `condition_name`, `code`, `clinical_status`, `verification_status`, `onset_date`, `resolved_date`, `recorded_at` |
| `PatientEncounterRow` | `patient_encounters` | `patient_id`, `encounter_type`, `occurred_at`, `clinician_id`, `notes` |
| `AuditEventRow` | `audit_events` | `organization_id`, `patient_id`, `actor_user_id`, `action`, `target_type`, `target_id`, `details_json`, `occurred_at` |

### 1.2 Backend Services & APIs
- **Medication CRUD (`backend/app/api/medications.py`):**
  - `POST /patients/{patient_id}/medications` creates `MedicationSourceRow` + `PatientMedicationRow` + `MedicationChangeRow(change_type="created")` + `AuditEventRow(action="medication_created", target_type="patient_medication")`.
  - `PATCH /patients/{patient_id}/medications/{medication_id}` updates fields and creates `MedicationChangeRow(change_type="status_changed" | "updated")` + `AuditEventRow(action="medication_updated", target_type="patient_medication")`.
  - `POST /patients/{patient_id}/medications/{medication_id}/discontinue` sets `discontinued_at` + `MedicationChangeRow(change_type="discontinued")` + `AuditEventRow(action="medication_discontinued", target_type="patient_medication")`.
  - `GET /patients/{patient_id}/medications/{medication_id}/history` returns per-medication `MedicationChangeRow`s ordered by `recorded_at`.
- **Reconciliation (`backend/app/api/reconciliation.py`):**
  - Writes `MedicationChangeRow` when reconciliation decisions update/apply medication records.
- **Assessment & Comparison (`backend/app/services/assessment_service.py`):**
  - `compare_assessments(db, baseline_id, current_id, context)` compares two assessments of the same patient by `_base_sig(alert)` (`issue_type`, `rule_id`, `med_ids or med_names`, `ingredients`, `ctx_tag`), returning `new_findings`, `resolved_findings`, `persistent_findings`, `changed_findings`, `uncertain_findings`, `version_changes`, `medications_added`, `medications_removed`.
- **Reassessment Trigger (`backend/app/services/dashboard_service.py`):**
  - `reassessment_queue` detects patients whose `PatientMedicationRow.updated_at`, `MedicationChangeRow.effective_at`, `ClinicalObservationRow.recorded_at`, `PatientConditionRow.recorded_at`, or `AuditEventRow.occurred_at` (`target_type in ("medication", "observation", "condition")`) is newer than `MAX(AssessmentRow.created_at)`.

### 1.3 Frontend Routes & Components
- **Existing:** `/patients/[id]` (`PatientMedicationManager`, `PatientClinicalHistory`, `PatientContextManager`, `PatientMedicationReconciliation`, assessment history table), `/assessments/[id]` (inline comparison selector calling `api.compareAssessments`), `/workqueue`, `/alerts/[id]`, `/` Overview (`reassessment_queue`).
- **Planned / Disabled in `frontend/lib/navigation.ts`:**
  - `Monitoring` (`/monitoring`, `available: false`, `badge: "Planned"`)
  - `Analytics` (`/analytics`, `available: false`, `badge: "Planned"`)

---

## 2. Capability & Gap Matrix (7.1–7.9)

| Subphase | Existing Foundation | Gaps Found in `6cfe585` | Reuse / New Modules & Changes |
|---|---|---|---|
| **7.1 Medication Event Timeline** | `MedicationChangeRow` + per-med `/history` endpoint; `AuditEventRow` | 1) No **patient-wide** unified medication timeline endpoint combining `MedicationChangeRow`, `MedicationOrderRow`, `MedicationAdministrationRow`, and identity corrections.<br>2) `PATCH /medications/{id}` classifies dosage/strength/route/frequency/formulation edits generically as `"updated"`, and passes `row.effective_at or now` even when `effective_at` was not supplied.<br>3) `AuditEventRow` in `medications.py` uses `target_type="patient_medication"` (`"medication_created"`, `"medication_updated"`, `"medication_discontinued"`), whereas `dashboard_service.py` queries `target_type in ("medication", "observation", "condition")` and `action in ("create", "update", "discontinue", "delete")` — **event vocabulary mismatch**.<br>4) Identity corrections in `catalogue.py` / resolver do not emit `MedicationChangeRow`. | Reuse `MedicationChangeRow` & `medications.py` `_record_change`; refine `change_type` (`dosage_changed`, `formulation_changed`, `identity_corrected`, `verification_changed`); align `dashboard_service.py` audit filter to include `"patient_medication"` + `"medication_*"`; add `GET /patients/{id}/timeline`. |
| **7.2 Longitudinal Assessment History** | `AssessmentRow`, `AssessmentMedicationSnapshotRow`, `GET /assessments/patients/{id}/history` | History endpoint returns summary counts only; does not bundle context snapshot (`egfr`, `age`, `pregnant`), completeness status, rule/evidence version summary, or linked medication snapshot count in one chronological view. | Extend `get_patient_history` (or add longitudinal projection) reusing `AssessmentRow.summary_json` & `AssessmentMedicationSnapshotRow`. |
| **7.3 + 7.4 Risk Diff Engine & Advanced Comparison** | `compare_assessments()` in `assessment_service.py` + `GET /assessments/compare` | 1) **False resolution risk:** any finding in baseline missing from current is placed in `resolved_findings` without distinguishing *medication stopped*, *incomplete/failed evaluator*, *missing clinical context (e.g. eGFR)*, or *rule/evidence retired*.<br>2) Does not diff patient clinical context (`egfr`, `age`, `weight_kg`, `pregnant`, `diagnoses`) or medication dose/status changes between the two assessments (`medications_changed`).<br>3) Lives inside `assessment_service.py` rather than a dedicated reusable `RiskDiffEngine` module. | Extract & extend into `backend/app/clinical/risk_diff.py` called by `assessment_service.compare_assessments`; classify disappeared findings as `mitigated_by_med_change`, `indeterminate_incomplete_context`, or `superseded_by_rule_change` instead of assuming clinical resolution. |
| **7.5 Longitudinal Analytics & Trends** | `AssessmentRow`, `AssessmentMedicationSnapshotRow`, `ClinicalObservationRow` | No time-series endpoint for medication count, interaction/duplicate/renal/contraindication counts, severity distribution, unresolved alert counts, or medication identity uncertainty across historical assessments. | Add `backend/app/services/longitudinal_service.py` + `GET /patients/{id}/trends` (computed strictly from historical `AssessmentRow` + `AssessmentMedicationSnapshotRow` + `ClinicalObservationRow`). |
| **7.6 + 7.7 Continuous Monitoring & Scheduled Reassessment** | `dashboard_service.py` `reassessment_queue` (read-only query) | No persistent `reassessment_requests` / `monitoring_schedules` tables, no idempotency key to prevent duplicate triggers, no configurable review cadence / due dates / snooze / completion linkage. | Add migration `0020` for `monitoring_schedules` & `reassessment_requests` (with unique active idempotency constraint + patient-level RLS), plus `backend/app/services/monitoring_service.py` & `/monitoring` API. |
| **7.8 Monitoring & Review Workspace** | `/monitoring` and `/analytics` nav items are `Planned` | No patient longitudinal timeline UI, no dedicated Risk Diff explanation panel, no `/monitoring` workspace page for overdue/pending/triggered reassessments. | Enable `/monitoring` (and patient Timeline/Trends tab on `/patients/[id]`) reusing `SeverityBadge`, `ErrorPanel`, and `compareAssessments` contracts. |
| **7.9 Security & Release Verification** | `patient_access_exists`, `bind_rls_context`, `0019` RLS | Must enforce patient-level RLS on any new `monitoring_schedules` / `reassessment_requests` tables, verify bitemporal timezone safety, and test concurrent assessment creation. | Migration `0020` RLS policies + live PostgreSQL `SET LOCAL ROLE authenticated` check + Phase 7 integration suite. |

---

## 3. Database & Event Model Recommendations

1. **Preserve existing immutable history:** Keep `assessments`, `assessment_medication_snapshots`, `alerts`, `alert_reviews`, `alert_assignments`, and `medication_changes` append-only/immutable.
2. **Refine `MedicationChangeRow` semantics (no schema break needed):**
   - Standardize `change_type` values: `created`, `dosage_changed`, `formulation_changed`, `status_changed`, `discontinued`, `identity_corrected`, `verification_changed`, `updated`.
   - Always record both `effective_at` (when clinically effective, defaulting to `now` on updates unless caller provides explicit `effective_at`) and `recorded_at` (server UTC timestamp).
3. **New Tables (Migration `0020` — planned for 7.6–7.7):**
   - `monitoring_schedules`: `id`, `organization_id`, `patient_id`, `cadence_days` (configurable per patient/clinic, never hardcoded universal clinical intervals), `next_due_at`, `last_assessed_at`, `status` (`active` | `paused`), `created_by`, `created_at`, `updated_at`.
   - `reassessment_requests`: `id`, `organization_id`, `patient_id`, `trigger_type` (`medication_change` | `observation_change` | `condition_change` | `scheduled_due` | `manual`), `trigger_ref_id`, `reason`, `status` (`pending` | `completed` | `dismissed`), `due_at`, `completed_assessment_id`, `idempotency_key`, `created_at`, `resolved_at`.
   - Partial unique index on `(patient_id, status)` or `idempotency_key` so repeated triggers for the same pending patient/event are idempotent.

---

## 4. API Integration Contracts (Planned for 7.1–7.8)

- `GET /patients/{patient_id}/timeline` (`patient.read`): unified bitemporal chronological stream of `MedicationChangeRow`, `ClinicalObservationRow`, `PatientConditionRow`, `PatientEncounterRow`, and `AssessmentRow` events (`event_id`, `event_type`, `effective_at`, `recorded_at`, `actor_id`, `actor_name`, `source`, `summary`, `previous_state`, `new_state`, `reason`).
- `GET /assessments/compare?baseline_id=...&current_id=...` (`assessment.read`): extended backwards-compatibly with `context_diff`, `medications_changed`, and `disappeared_findings` (distinguishing `mitigated_by_med_change` vs `indeterminate_incomplete_context` vs `superseded_by_rule_change` alongside existing `new_findings`, `resolved_findings`, `persistent_findings`, `changed_findings`).
- `GET /patients/{patient_id}/trends` (`patient.read`): chronological series from historical `AssessmentRow`s (`assessment_id`, `assessed_at`, `medication_count`, `unresolved_med_count`, `total_alerts`, `high_count`, `moderate_count`, `interaction_count`, `duplicate_count`, `renal_count`, `contraindication_count`, `open_alert_count`).
- `GET /monitoring/overview` & `POST /monitoring/patients/{patient_id}/schedule` & `POST /monitoring/requests/{request_id}/complete` (`patient.read` / `patient.update`): manage configurable reassessment schedules and triggered reassessment requests.

---

## 5. Frontend Integration Plan

- **Patient Workspace (`/patients/[id]`):** Add a **Timeline & Trends** section showing the bitemporal medication/clinical event timeline and longitudinal risk trend summary from historical assessments.
- **Assessment Comparison (`/assessments/[id]`):** Upgrade comparison view to display `context_diff`, `medications_changed`, and explicit indeterminate/incomplete-context warnings for disappeared alerts.
- **Monitoring Workspace (`/monitoring`):** Enable the `Monitoring` nav item in `frontend/lib/navigation.ts` and build `/monitoring` showing pending/overdue reassessment requests, configurable schedule controls, and one-click navigation to run reassessment.

---

## 6. Security & RLS Considerations

- Every new endpoint must call `require_permission(...)`, `require_patient_access(..., "read" | "write")`, and `bind_rls_context(db, context, ...)`.
- `monitoring_schedules` and `reassessment_requests` in migration `0020` must enable `FORCE ROW LEVEL SECURITY` using `medisentry_can_access_patient(patient_id::text, ...)` matching `0004` / `0018` / `0019`.
- Cross-patient comparisons must continue rejecting mismatched `patient_id`s (`422` / `ValueError`).

---

## 7. Testing Strategy

- Unit tests for `RiskDiffEngine` (disappeared finding under incomplete assessment, severity escalation, rule/evidence version change, context diff, multiplicity mismatch).
- Integration tests for bitemporal timeline (`effective_at` vs `recorded_at`), dosage/formulation/identity change classification, `AuditEventRow` vocabulary alignment in `dashboard_service.py`, idempotent reassessment requests, and patient-level isolation.
- Live PostgreSQL RLS verification (`SET LOCAL ROLE authenticated`) for `monitoring_schedules` and `reassessment_requests`.
- Frontend `tsc --noEmit` + `next build`.

---

## 8. Ordered Implementation Plan (7.1–7.9)

1. **7.1–7.2 (Medication Event Timeline & Longitudinal History):** Fix `medications.py` change classification & `effective_at` default, align `dashboard_service.py` audit event types (`"patient_medication"`), add `GET /patients/{id}/timeline` and enriched longitudinal assessment history.
2. **7.3–7.4 (Risk Diff Engine & Advanced Comparison):** Implement `backend/app/clinical/risk_diff.py` and wire into `compare_assessments` without breaking existing fields.
3. **7.5 (Longitudinal Analytics):** Implement `longitudinal_service.py` + `GET /patients/{id}/trends`.
4. **7.6–7.7 (Continuous Monitoring & Scheduled Reassessment):** Migration `0020` (`monitoring_schedules`, `reassessment_requests`, RLS), idempotent trigger service, and `/monitoring` API.
5. **7.8 (Monitoring & Timeline UI):** Wire `/patients/[id]` Timeline/Trends, `/assessments/[id]` Risk Diff upgrades, and `/monitoring` workspace.
6. **7.9 (Security & Release Verification):** Full `mypy`, `pytest`, `npm run typecheck && npm run build`, live Supabase `0020` migration + `alembic check` + `SET LOCAL ROLE authenticated` RLS test.

---

## 9. Key Architectural Risks & Unresolved Decisions

1. **Audit event mismatch (confirmed in `6cfe585`):** `medications.py` writes `target_type="patient_medication"` (`medication_created`/`medication_updated`/`medication_discontinued`), while `dashboard_service.py` currently filters `target_type in ("medication", "observation", "condition")` and `action in ("create", "update", "discontinue", "delete")`. Must unify in 7.1 so live medication edits/discontinuations trigger via both `MedicationChangeRow` and `AuditEventRow`.
2. **False resolution on incomplete assessments:** `compare_assessments()` currently places any missing finding into `resolved_findings` even when `current_completeness == "incomplete"`. Must be separated in 7.3–7.4.
3. **Monitoring cadence governance:** Scheduled reassessment intervals must be configurable per organization/patient (`cadence_days`), never hardcoded as universal clinical rules.
4. **H4 Isolation:** `backend/app/h4/` must remain 100% untouched throughout Phase 7.
