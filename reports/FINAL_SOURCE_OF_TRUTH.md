# MediSentry — Final Source of Truth (`04d9773`)

**Audit Date:** 2026-12-19  
**Purpose:** Reconcile Git state, model/dataset/evaluator versions, benchmark history, full test results, Alembic migration head, and submission archive checksum into one authoritative record.

---

## 1. Git & Working-Tree State
- **Branch:** `main` (`main...origin/main`)
- **Current HEAD Commit:** `04d9773ed93882190f495ee9d19e3858d9dfe9f2`
- **Preserved Baseline Commit:** `700d9d5` (`reports/h4_baseline_700d9d5_5seed.json`)
- **Working Tree at Audit Start:** Clean (`0` modified/untracked files before Phase A–J reports)
- **Alembic Migration Head (Repo):** `0037_phase4_3_b5_rbac (head)`

---

## 2. Model, Dataset, & Evaluator Provenance
- **ML Artifact:** `backend/app/h4/artifacts/h4_ml_resolver.joblib`
- **Model Family (`model_metadata.json`):** `TF-IDF(char_wb 2-5 + word 1-2) + LogisticRegression(non_drug) + LinearSVC + PlattCalibration` (random_state `42`, `1,200` dev / `300` holdout patients, OOF acc `0.9859`, single-split holdout acc `0.9893`, ECE `0.0045`, Brier `0.0085`).
- **Dataset:** `dataset/new/H4_Medication_Safety_Checker/data/` (`patients_train.csv`: `1,500` patients; `patients_test.csv`: `3,500` patients, `20,867` entries; `drug_reference.csv`, `interactions.csv`, `duplicate_therapy_groups.csv`, `renal_rules.csv`, `contraindications` / `conditions.csv`, `combination_brands.csv`).
- **Official Evaluator:** `dataset/new/H4_Medication_Safety_Checker/evaluate.py` (unmodified).

---

## 3. Benchmark Provenance (Distinguishing All Snapshots)

| Snapshot | Scope & Methodology | Primary Score | Resolution Acc | Serious Recall | Near-Miss Recall | Precision |
|---|---|---:|---:|---:|---:|---:|
| **Baseline (`700d9d5`)** (`reports/h4_baseline_700d9d5_5seed.json`) | 5-seed `GroupShuffleSplit` (1,200 dev / 300 unseen holdout) | `0.9390 ± 0.0173` | `0.9939 ± 0.0014` | `0.9677 ± 0.0086` | `0.9746 ± 0.0315` | `0.9613 ± 0.0109` |
| **Intermediate (`04d9773` pre-1-line fix)** | 5-seed `GroupShuffleSplit` before `"asa"` + `ml_non_drug` fix | `0.9669 ± 0.0143` | `0.9976 ± 0.0009` | `0.9991 ± 0.0018` | `1.0000 ± 0.0000` | `0.9700 ± 0.0119` |
| **Current Authoritative (`04d9773`)** (`reports/h4_repeated_holdout_summary.json`) | **5-seed `GroupShuffleSplit` on exact final code** | **`0.9675 ± 0.0136`** | **`0.9988 ± 0.0010`** | **`1.0000 ± 0.0000`** | **`1.0000 ± 0.0000`** (`84/84`) | **`0.9700 ± 0.0119`** |
| **Clean-Room Train** (from extracted `QuantumQuotients_H4.zip`) | `run_h4.py --split train` + `evaluate.py` (`1,500` train patients) | `0.9655` | `0.9993` | `0.9915` | `1.0000` (`90/90`) | `0.9709` |

---

## 4. Submission Archive Integrity
- **File:** `dist/QuantumQuotients_H4.zip` (`63,619,535` bytes / `60.67 MB`, `729` files)
- **SHA-256:** `d68554f5cdd0f67fc71b265278db65f3ac3255bfd9454314b55829e96e2257ef`
- **Root entries (4 exact):** `['.gitignore', 'FULL_CODE', 'README.md', 'submission']`
- **Submission CSVs:** `submission/H4_predictions.csv` (`5,857` alert rows), `submission/H4_resolution.csv` (`20,867` resolution rows)

---

## 5. Exact Test & Static Analysis Status at `04d9773`
- **`mypy app`:** `0` issues across `189` source files.
- **`pytest tests/clinical tests/unit/test_h4_pipeline.py tests/unit/test_h4_ml_verification.py -q`:** `34 passed in 23.84s`.
- **Full `pytest -q` (current):** **`234 passed, 1 skipped, 9 failed`** in `49.94s` — **0 offline/code failures**:
  - All **9** failures are external Supabase DNS errors in this offline sandbox (`failed to resolve host 'aws-0-ap-southeast-2.pooler.supabase.com'`): `test_phase4_3_group_b2...`, `b3b...`, `b5b...`, `b5c...`, `test_phase4_4_workflow5...`, `test_phase7_11...`, `test_8_9_1...` (x2), and `test_live_postgresql_phase9...`.
  - Both Alembic migration tests (`test_alembic_migrations.py`) and all 3 previously stale unit fixtures (`test_clinical_orm_integration.py`, `test_phase_5_final_hardening.py`, `test_reconciliation_workflow.py`) now **PASS**.
- **Frontend (`npm run lint` / `typecheck` / `build`):** `0` ESLint errors (`34` warnings, down from `54`), `0` TypeScript errors, `17/17` static pages built.
