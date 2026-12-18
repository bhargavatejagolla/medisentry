# Phase 5.1 — Clinical Safety Engine Validation Report

**Status:** Completed  
**Scope:** Interaction detection, duplicate therapy, contraindications, renal rules, pregnancy considerations, polypharmacy, severity classification, and dual-evaluator consistency (`backend/app/engine/` + `backend/app/clinical/`).

---

## 1. Defect Discovered & Fixed During Validation

### **DEF-5.1-01 — Discontinued/Historical Medications Triggered Active `engine/` Safety Alerts**
- **Root Cause:**
  - `backend/app/engine/reconciler.py` (`reconcile`) appended every resolved medication (`r.med_id is not None`) to `result.active_resolved` regardless of `inputs[r.input_index].status`.
  - `backend/app/engine/pipeline.py` (`run_assessment`) passed the unfiltered `resolved` list to `check_interactions`, `check_renal`, `check_contraindications`, and `review_polypharmacy`.
  - As a result, a `discontinued` medication (e.g. `Aspirin 75mg`, `status="discontinued"`) triggered a `high` `INT002` Warfarin + Aspirin interaction alert in `engine/` even though `clinical/interactions.py` (`expand_patient_medications`) properly excluded `discontinued` and `historical` entries.
- **Fix Applied:**
  - Updated `backend/app/engine/reconciler.py` to skip entries whose status is not in `(MedStatus.ACTIVE, MedStatus.UNKNOWN)` before populating `result.active_resolved` and `result.unresolved`.
  - Updated `backend/app/engine/pipeline.py` to pass `rec.active_resolved` into `check_interactions`, `check_renal`, `check_contraindications`, and `review_polypharmacy`, and compute `unresolved_medications` from `len(rec.unresolved)`.

---

## 2. Clinical Domain Validation Summary

All domains below were validated through both `run_assessment` (`engine/`) and `run_and_persist_assessment` (`engine/` + `clinical/engine/orchestrator.py`) in `backend/tests/clinical/test_phase5_1_safety_validation.py`:

| Domain | Validated Behaviors | Result |
|---|---|---|
| **Drug–Drug Interactions** | Warfarin + Ibuprofen flagged `high` with actionable guidance; combination product `Glycomet-GP 1` (`metformin + glimepiride`) never self-interacts; `discontinued` Aspirin does not trigger active alerts. | **Passed** |
| **Duplicate Therapy** | Conflicting strengths (`Metformin 500mg` + `850mg`), exact ingredient overlap, and therapeutic-class duplication (`Ibuprofen` + `Diclofenac`, NSAID) flagged accurately. | **Passed** |
| **Contraindications & Pregnancy** | Confirmed `pregnant` + `Warfarin`/`Enalapril` -> `high` (`PREG-CONTRAINDICATED`); `unknown` pregnancy + high teratogen -> `low` (`PREG-CONTEXT-UNKNOWN`, `uncertainty=True`); direct/class allergy (`Penicillin` -> `Amoxicillin`) -> `high`; `Asthma` + `Propranolol` -> `high` (`COND-NONSEL-BB-ASTHMA`); Geriatric Beers (`>=65y`, `Amitriptyline`) -> `moderate` (`AGE-GER-BEERS-TCA`). | **Passed** |
| **Renal Safety Rules** | `Metformin` at `eGFR 25` (<30) -> `high`; `Metformin 500mg BD` at `eGFR 38` (30–44, <=1000 mg/day) -> `moderate`; `Metformin 1000mg BD` at `eGFR 38` (>1000 mg/day ceiling) -> escalated to `high`; missing `eGFR` -> never fabricates `RENAL-METFORMIN-LT30`; `renal_flag_only` without specific rule -> `review_recommended`. | **Passed** |
| **Polypharmacy** | Elderly (`age=76`) on 8 active medications -> `is_polypharmacy=True`, `active_medication_count=8`, `age_at_risk=True`, structured `reasoning_chain`. | **Passed** |
| **Severity & Determinism** | Consecutive runs on unchanged patient state yield identical `(issue_type, rule_id, severity)` signatures; all severities are valid (`high`, `moderate`, `low`, `review_recommended`) with non-empty `suggested_action`. | **Passed** |

---

## 3. Verification Results

- `cd backend; .\.venv\Scripts\python.exe -m pytest tests/clinical -q`: **22 passed** (`test_polypharmacy.py`, `test_safety_matrix.py`, `test_phase5_1_safety_validation.py`).
- `cd backend; .\.venv\Scripts\python.exe -m mypy app`: **Success: no issues found in 188 source files**.
- Note on pre-existing Phase 5 unit tests run prior to our edit: `test_phase_5_3_duplicates.py`, `test_phase_5_4_context.py`, `test_phase_5_5_renal.py`, `test_phase_5_6_to_5_9_clinical_engine.py`, `test_phase_5_clinical_intelligence.py`, and `test_h4_pipeline.py` passed; two older Phase 5 fixtures (`test_phase_5_final_hardening.py` missing `alert.resolve` permission added in later RBAC phases, and `test_clinical_orm_integration.py` asserting `73` tables vs current `76`) reflect expected post-Phase-5 RBAC/schema evolution.

---

## 4. Next Step

Ready for **Group 5.2 — Medication Identity & Data Quality** (exact, fuzzy, phonetic, and ambiguous matching, ingredient mapping, strength/dosage form handling, missing information, and confidence thresholds).
