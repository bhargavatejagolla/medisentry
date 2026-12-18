# Phase 5.0 — Repository and Clinical Architecture Audit

**Status:** Completed (Read-Only Audit)  
**Scope:** End-to-end clinical decision flow, data provenance, medication identity resolution, safety rule execution & prioritization, evidence governance, human review/escalation lifecycle, and architectural duplication/gap findings prior to **Group 5.1 — Clinical Safety Engine Validation**.

> **Audit Constraint:** Strictly read-only. No clinical engine code, database grants, or migrations were modified.

---

## 1. Executive Summary

MediSentry's clinical architecture is built around a **deterministic safety core** with an **optional LLM prose formatting boundary** (`backend/app/intelligence/`), persisted in PostgreSQL with organization-scoped Row-Level Security (RLS) and RBAC enforcement.

However, the audit confirms **three distinct medication/clinical pipelines** in the repository:
1. **Offline HC-04 Batch Pipeline (`backend/app/h4/`)**: Evaluates synthetic CSV splits (`patients_{split}.csv`) into `H4_predictions.csv` and `H4_resolution.csv` (`run_h4_pipeline` in `backend/app/h4/pipeline.py`).
2. **Pure-Python Runtime Engine (`backend/app/engine/`)**: Evaluates `ReferenceData` (`data/reference`) via `run_assessment()` (`backend/app/engine/pipeline.py`).
3. **DB-Backed Clinical Orchestrator (`backend/app/clinical/`)**: Evaluates PostgreSQL-backed clinical context, ingredient expansion, and governed evidence via `run_clinical_orchestration()` (`backend/app/clinical/engine/orchestrator.py`).

In live FastAPI execution (`assessment_service.run_and_persist_assessment()`), **both** `engine/pipeline.py` and `clinical/engine/orchestrator.py` run and their findings are merged/deduplicated by `(issue_type, rule_id, med_names)`.

---

## 2. Clinical Decision Flow (UI -> API -> Engine -> Persistence)

1. **Frontend Trigger**:
   - Clinician/staff workspaces and `frontend/app/assessments/[id]/page.tsx` call the typed API client (`api.getAssessment`, `api.history`, `api.compareAssessments`, and assessment run endpoints).
2. **FastAPI Endpoint (`backend/app/api/assessments.py`)**:
   - `POST /assessments/preview` (`assessment.preview`): Non-persisted preview assessment.
   - `POST /assessments/patients/{patient_id}` (`assessment.run`): Verifies patient access (`require_patient_access`) and delegates to `assessment_service.run_and_persist_assessment()`.
3. **Orchestration & Persistence (`backend/app/services/assessment_service.py`)**:
   - Loads `ReferenceData` via `get_reference()` (`data/reference`).
   - Runs `engine.pipeline.run_assessment(patient, reference, prose_formatter=...)`:
     - `MedicationResolver.resolve` -> `reconcile` -> `check_interactions` + `check_renal` + `check_contraindications` + `check_duplicates` -> `review_polypharmacy` -> `prioritize` -> `explain`.
   - Runs `clinical.engine.run_clinical_orchestration(db, patient_row)`:
     - Stage 1: `build_clinical_patient_context` (with `_fallback_context` protection if context builder fails).
     - Stage 2–3: `expand_patient_medications`, `evaluate_ingredient_interactions`, `evaluate_duplicate_therapies`, `evaluate_renal_dose_safety`, contraindications, `build_polypharmacy_intelligence`, and `prioritize_clinical_findings`.
   - Merges findings from both evaluators, deduplicates `(issue_type, rule_id, med_names)`, tracks `assessment_completeness`, `incomplete_reasons`, `failed_evaluators`, `disclaimer`, and `no_issue_statement`, and persists `AssessmentRow` + `AlertRow`.
4. **LLM Prose Boundary (`backend/app/intelligence/`)**:
   - `groq_client.py` (`format_alert_prose`) is injected as an optional `prose_formatter` inside `explain()`, backed by deterministic `fallbacks.py` and `safety_validator.py`. LLM output cannot alter severity, rule IDs, or clinical findings.

---

## 3. Data Provenance & Clinical Context Flow

`backend/app/clinical/context.py` builds `ClinicalPatientContext` from PostgreSQL patient records:
- **Demographics (`ContextDemographics`)**: `patient_id`, `age`, `weight_kg`, `egfr`, `pregnant`, `pregnancy_status` (`unknown | pregnant | not_pregnant | not_applicable`).
- **Allergies (`ContextAllergy`)**: `allergy_id`, `substance`, `reaction`, `severity`, `clinical_status`, `verification_status`, `source`. Separated into `active_allergies` vs `inactive_or_unconfirmed_allergies`.
- **Diagnoses (`ContextDiagnosis`)**: `condition_id`, `condition_name`, `clinical_status`, `verification_status`, `source`. Separated into `active_diagnoses`, `unconfirmed_diagnoses`, and `inactive_or_resolved_diagnoses`.
- **Observations (`ContextObservation`)**: `observation_id`, `observation_type`, `value_numeric`, `value_text`, `unit`, `observed_at`, `age_days`, `is_stale` (using `DEFAULT_STALE_OBSERVATION_DAYS = 90`).
- **Medications (`ContextMedicationSummary` & `AssessmentMedicationSnapshotRow`)**: Preserves provenance (`verified` vs `unconfirmed` / patient-reported) and captures point-in-time medication snapshots per assessment.

---

## 4. Medication Identity Resolution Flow

- **Runtime Resolver (`backend/app/engine/resolver.py`)**:
  - Tiered matching:
    1. Exact generic match
    2. Exact brand match
    3. Fuzzy matching on generic + brand (`rapidfuzz`, `FUZZY_MIN_SCORE = 60`)
    4. Phonetic fallback (`jellyfish.metaphone`)
  - Confidence thresholds: `CONFIDENCE_AUTO_ACCEPT = 0.92`, `CONFIDENCE_AMBIGUOUS = 0.75`, computed via `_compute_confidence(top1, top2)`.
- **Ingredient Expansion (`backend/app/clinical/interactions.py`)**:
  - `expand_patient_medications` expands catalogue/combination products into active ingredients (`ExpandedMedication`) so interactions and duplicate therapies are evaluated at the ingredient level.
- **Offline HC-04 Resolver (`backend/app/h4/`)**:
  - `H4MedicationResolver` resolves CSV medication strings independently for benchmark evaluation (`H4_resolution.csv`).
- **Prescription OCR & Reconciliation (`backend/app/api/reconciliation.py`)**:
  - OCR extraction drafts flow into pharmacist review and reconciliation sessions (`PrescriptionReviewWorkspace`, `reconciliation.py`) without silently promoting unverified OCR extractions to verified medication history.

---

## 5. Safety Rule Execution, Prioritization & Evidence Registry

- **Dual Safety Evaluators**:
  - `engine/` checks interactions, renal safety, contraindications, duplicates, and polypharmacy against `ReferenceData`.
  - `clinical/` checks ingredient interactions (`interactions.py`), duplicate therapies (`duplicates.py`), renal dose safety (`renal.py`), contraindications (`contraindications.py`), and polypharmacy (`polypharmacy.py`), producing `UnifiedClinicalFinding` and `RuleExecutionTrace`.
- **Prioritization (`backend/app/clinical/engine/prioritizer.py`)**:
  - `score_finding_dimensions` and `prioritize_clinical_findings` rank findings to mitigate alert fatigue.
- **Evidence Governance (`backend/app/clinical/evidence.py`)**:
  - Backed by `ClinicalSourceRow`, `ClinicalEvidenceRegistryRow`, `ClinicalRuleRow`, `ClinicalRuleEvidenceRow`, and `DrugInteractionRuleRow`.
  - `compute_evidence_freshness()` classifies evidence as `retired`, `unverified`, `not_yet_effective`, `expired`, `expiring_soon` (<= 30 days), or active/approved without conflating governance approval with clinical validity.

---

## 6. Human Review, Escalation & Audit Lifecycle

- **Alert Review & Escalation (`alerts.py`)**:
  - Clinicians and pharmacists review `AlertRow` items, record decisions/resolutions, and escalate findings to eligible assigned clinicians (validated against active membership, profile, and `assessment.run` permission).
- **Pharmacist Reconciliation (`reconciliation.py`)**:
  - Identity confirmation is separated from clinical medication verification; pharmacist verification gates entry into verified patient medication history.
- **Audit Trail (`app/audit/service.py`)**:
  - `record_event()` persists `AuditEventRow` records across assessments, evidence governance, reconciliation, and alert/escalation actions.

---

## 7. Architectural Findings & Recommendations for Group 5.1+

| ID | Finding | Impact / Risk | Target Validation Group |
|----|---------|---------------|-------------------------|
| **F-01** | **Dual runtime evaluators (`engine/` + `clinical/`)** run in parallel inside `run_and_persist_assessment()` and deduplicate by `(issue_type, rule_id, med_names)`. | If rule IDs or `issue_type` labels diverge between `ReferenceData` and DB `ClinicalRuleRow` / `clinical/`, duplicate or subtly inconsistent alerts could surface. | **Group 5.1 & 5.5** |
| **F-02** | **Offline `h4/` pipeline is separate from runtime `engine/` + `clinical/`**. | HC-04 benchmark metrics (`H4_predictions.csv`) do not automatically validate runtime DB-backed rules unless cross-checked against the same clinical scenarios. | **Group 5.1 & 5.2** |
| **F-03** | **Evidence freshness & unconfirmed provenance handling** (`compute_evidence_freshness`, `is_stale`, `unconfirmed_diagnoses`, `inactive_or_unconfirmed_allergies`). | Must verify that unconfirmed/stale inputs neither silently trigger false-certainty alerts nor get silently dropped without surfacing `incomplete_reasons`. | **Group 5.3 & 5.4** |
| **F-04** | **LLM `prose_formatter` fallback & safety validation boundary** (`intelligence/safety_validator.py`). | Must verify deterministic fallback and zero severity/finding mutation under malformed or unavailable LLM responses. | **Group 5.4** |

---

## 8. Readiness for Group 5.1

The read-only architectural audit is complete. Ready to proceed to **Group 5.1 — Clinical Safety Engine Validation** (interactions, duplicate therapy, contraindications, renal rules, pregnancy considerations, polypharmacy, and severity classification).
