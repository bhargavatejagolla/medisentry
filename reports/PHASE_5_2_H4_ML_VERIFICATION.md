# Phase 5.2 — HC-04 ML Verification, Calibration & Submission Audit

**Status:** Completed (8/8 Checklist Items Verified)  
**Model Artifact:** `backend/app/h4/artifacts/h4_ml_resolver.joblib`  
**Metadata:** `backend/app/h4/artifacts/model_metadata.json`

---

## 1. 8/8 Verification Checklist

| # | Check | Verification Method | Result |
|---|---|---|---|
| 1 | **Patient-grouped train/val isolation** | `GroupShuffleSplit(test_size=0.20, random_state=42)` + 5-fold `GroupKFold(patient_id)` with explicit `isdisjoint` assertions; zero `train_labels.csv` or `patients_test.csv` usage. | **Passed** |
| 2 | **`STOP` / discontinued medication handling** | Verified `STOP syr Potklor`, `x Brufen 400 PRN stopped`, `Tab Daonil 2.5 mg od (stop)`, `T Nucoxia 60 mg SOS -- D/C`, and `Tab. atenolol od - hold` set `is_stopped=True` and emit **zero** active alerts in `evaluate_patient_h4`. | **Passed** |
| 3 | **Combination-brand & strength resolution** | Verified `Glycomet-GP 1` -> `(glimepiride, metformin)`, `budesonide/formoterol` -> `(budesonide, formoterol)`, `carbidopa-levodopa` -> `(carbidopa, levodopa)`, and `L-Thyroxine` -> `(levothyroxine,)` without over-splitting single hyphenated brands. | **Passed** |
| 4 | **Confidence calibration (Platt scaling)** | Fitted `LogisticRegression` Platt scaler on 5-fold dev OOF `[top1_score, margin]` features; evaluated on 20% unseen holdout patients: **ECE = `0.0045`**, **Brier = `0.0085`**. | **Passed** |
| 5 | **Independent patient-grouped final evaluation** | 20% unseen-patient holdout (`300` patients, `1,771` entries) achieved **`0.9893` (98.93%)** exact resolution accuracy. | **Passed** |
| 6 | **Audit all 20,867 test medication entries** | `submission/H4_resolution.csv` verified 1:1 against `patients_test.csv` (`20,867` rows, `20,518` resolved); every `resolved_generic` maps strictly to `drug_reference.csv` or empty. | **Passed** |
| 7 | **Validate all 5,818 generated alerts & schemas** | `submission/H4_predictions.csv` verified for exact column schema, zero duplicate `(patient_id, issue_type, drugs_involved)` alerts, valid severities, non-empty `suggested_action`, and `0.0 <= confidence <= 1.0`. | **Passed** |
| 8 | **Freeze model artifacts & reproducible config** | Frozen `h4_ml_resolver.joblib` + `model_metadata.json` generated deterministically via `backend/scripts/train_h4_ml.py` (`random_state=42`). | **Passed** |

---

## 2. Reproducible Training & Evaluation Summary

- **80% Dev Split (`1,200` patients, 5-fold `GroupKFold`):**
  - `C=1.0`, `nd_thresh=0.6`: `0.9854` OOF exact resolution accuracy
  - `C=2.0`, `nd_thresh=0.6`: **`0.9859`** OOF exact resolution accuracy (selected)
- **20% Unseen-Patient Holdout (`300` patients, `1,771` entries):**
  - Exact Resolution Accuracy: **`0.9893`**
  - Expected Calibration Error (ECE): **`0.0045`**
  - Brier Score: **`0.0085`**
- **Test Submission (`patients_test.csv` -> `submission/`):**
  - `3,500` patients · `20,867` medication entries · `20,518` resolved · `5,818` deduplicated safety alerts
