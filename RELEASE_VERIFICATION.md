# MediSentry — Release Verification Report

**Archive:** `dist/QuantumQuotients_H4.zip`  
**Size:** `63,601,467` bytes (`60.66 MB`, `718` files)  
**SHA-256:** `0aa59a6e734f5742410318ee484ae033f4210c6172555d491a54b00dced6cd64`

---

## 1. Archive Compliance & Asset Integrity
- **Root entries (4 exact):** `['.gitignore', 'FULL_CODE', 'README.md', 'submission']`
- **Submission CSVs:** `submission/H4_predictions.csv` (`5,857` alert rows) and `submission/H4_resolution.csv` (`20,867` resolution rows)
- **ML Artifact:** `FULL_CODE/backend/app/h4/artifacts/h4_ml_resolver.joblib` (+ `model_metadata.json`, `ranker_model.pkl`)
- **3D Anatomical Atlas Assets:** `atlas.json`, `ATTRIBUTION.md` (BodyParts3D CC BY 4.0), `LICENSE-ashemag-human-atlas.txt` (MIT), and all 8 `TARGET_SYSTEMS` chunks (`5, 6, 8, 9, 10, 11, 12, 13`) verified by `build_submission_zip.py`.
- **Secrets & Prohibited Data:** Zero `.env` secrets (only `.env.example` / `.env.local.example`), zero `*.db`, zero `dataset/`, zero nested `*.zip` files.

---

## 2. Clean-Room & Test Verification
- **Clean-room HC-04 execution (from extracted `FULL_CODE/`):**
  - `run_h4.py --split train` + official `evaluate.py`: **Exit 0** — `PRIMARY SCORE: 0.9655`, `Serious-issue recall: 0.9915`, `NEAR-MISS recall: 1.0000`, `Precision: 0.9709`, `Graded recall: 0.9939`, `Resolution accuracy: 0.9993`, `Noise alerts/patient: 0.0520`.
- **5-Seed Patient-Grouped Unseen Holdout (`eval_h4_holdout.py`):**
  - `Primary Score`: **`0.9669 ± 0.0143`** (min `0.9437`, max `0.9863`)
  - `Near-Miss Recall`: **`1.0000 ± 0.0000`** (`84/84` across all 5 splits)
  - `Serious Issue Recall`: **`0.9991 ± 0.0018`**
  - `Medication Resolution`: **`0.9976 ± 0.0009`**
- **Backend Static Analysis & Clinical/H4 Suite:**
  - `mypy app`: **0 issues** across `189` source files.
  - `pytest tests/clinical tests/unit/test_h4_pipeline.py tests/unit/test_h4_ml_verification.py -q`: **33 passed**.
- **Frontend Validation:**
  - `npm run lint` (`eslint .`): **0 errors** (`54` warnings).
  - `npm run typecheck` (`tsc --noEmit`): **0 errors**.
  - `npm run build` (`next build`): **0 errors** (`17/17` static pages generated).

*(Nothing has been committed or pushed to GitHub; awaiting explicit user approval.)*
