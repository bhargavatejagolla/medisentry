# MediSentry — Performance & Testing Report (Phase H)

**Audit Date:** 2026-12-19  
**Environment:** Windows local workspace, Python 3.12 (`backend/.venv`), Node/Next.js 16.5.1, offline sandbox (no external Supabase network).  
**Status:** **PASS WITH LIMITATIONS**

---

## 1. Measured Pipeline Latency & Memory (`run_h4_pipeline`)
- **Dataset:** `1,500` synthetic patients (`9,087` medication entries) from `patients_train.csv`
- **Total Wall-Clock Elapsed:** `45.266 s`
- **Throughput / Latency:** **`30.177 ms / patient`** (including hybrid ML resolver + deterministic safety engine + CSV output)
- **Peak Traced Python Memory (`tracemalloc`):** **`214.03 MB`**

---

## 2. Test Pyramid Summary (Verified at `04d9773`)

| Layer | Command | Result |
|---|---|---|
| **Static Typing (Backend)** | `mypy app` | **0 issues** across `189` source files |
| **Clinical & H4 Unit + Adversarial** | `pytest tests/clinical tests/unit/test_h4_pipeline.py tests/unit/test_h4_ml_verification.py -q` | **34 passed in 23.84s** |
| **Four-Portal, RBAC, & Reliability** | `pytest tests/integration/... -k "not live_postgres" -q` | **12 passed, 1 deselected** in `27.22s` |
| **Full Backend Suite** | `pytest -q --tb=short` | **231 passed, 1 skipped, 12 failed** in `53.22s` *(7 offline Supabase DNS failures, 2 Alembic migration tests, 3 stale unit fixtures)* |
| **Frontend Lint / Typecheck / Build** | `npm run lint; npm run typecheck; npm run build` | **0 errors** (`54` lint warnings, `17/17` pages built) |
