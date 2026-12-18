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
- **File:** `dist/QuantumQuotients_H4.zip` (`63,601,467` bytes / `60.66 MB`, `718` files)
- **SHA-256:** `0aa59a6e734f5742410318ee484ae033f4210c6172555d491a54b00dced6cd64`
- **Root entries (4 exact):** `['.gitignore', 'FULL_CODE', 'README.md', 'submission']`
- **Submission CSVs:** `submission/H4_predictions.csv` (`5,857` alert rows), `submission/H4_resolution.csv` (`20,867` resolution rows)

---

## 5. Exact Test & Static Analysis Status at `04d9773`
- **`mypy app`:** `0` issues across `189` source files.
- **`pytest tests/clinical tests/unit/test_h4_pipeline.py tests/unit/test_h4_ml_verification.py -q`:** `34 passed in 23.84s`.
- **Full `pytest -q` (run at `04d9773`):** **`231 passed, 1 skipped, 12 failed`** in `53.22s`:
  1. **7 offline sandbox failures** (cannot resolve `aws-0-ap-southeast-2.pooler.supabase.com` without network): `test_phase4_3_group_b2_live_postgresql_rls_directory_isolation`, `test_phase4_3_group_b3b_live_postgresql_rls_inspection`, `test_phase4_4_workflow5_live_postgresql_rls_isolation`, `test_live_postgres_pooled_advisory_lock_lifecycle`, `test_8_9_1_live_supabase_rls_policies_and_role_boundaries`, `test_8_9_1_live_supabase_cross_tenant_rls_behavior`, `test_live_postgresql_phase9_rls_and_cross_tenant_isolation`.
  2. **2 Alembic migration tests:** `tests/migrations/test_alembic_migrations.py::test_clean_sqlite_upgrade_and_drift_check` and `test_offline_postgres_sql_generation`.
  3. **3 stale unit fixtures from pre-RBAC/pre-verification-gate phases:**
     - `test_clinical_orm_integration.py::test_mappers_configure_and_create_33_tables` (`assert 76 == 73` — 3 tables added in later phases).
     - `test_phase_5_final_hardening.py::test_review_transitions_write_access_concurrency_and_cross_patient_compare` (`403` vs `200` — fixture missing Phase 4.3 RBAC permission).
     - `test_reconciliation_workflow.py::test_reconciliation_continue_confirms_and_audits` (`'unconfirmed' == 'verified'` — fixture predates separation of identity confirmation vs clinical verification).
- **Frontend (`npm run lint` / `typecheck` / `build`):** `0` ESLint errors (`54` warnings), `0` TypeScript errors, `17/17` static pages built.
