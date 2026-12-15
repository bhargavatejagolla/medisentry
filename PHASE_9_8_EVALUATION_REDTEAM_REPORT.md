# Phase 9.8 — Evaluation & Red-Team Report (`PHASE_9_8_EVALUATION_REDTEAM_REPORT.md`)

- **Implemented & Tested:** `backend/tests/integration/test_phase9_intelligence.py`, `test_phase9_verification.py`, and `test_phase9_5_to_9_9.py`.
- **Measured Metrics:**
  - `med-rank-v1` (20 identity groups, `171` train pairs, `68` test pairs, `17` held-out queries): LightGBM+Isotonic achieved `Recall@1 = 1.0`, `MRR = 1.0`, `NDCG@5 = 1.0`, `False-Match Rate = 0.0`, `Brier = 0.0071`, `ECE = 0.0409` vs Heuristic `Brier = 0.1505`, `ECE = 0.2577`.
- **Red-Team Scenarios Verified:** Wrong strength, wrong dosage form, missing combination ingredient, missing route (`None`), expired evidence exclusion, jurisdiction mismatch, prompt injection in source document, empty catalogue/graph unavailable reporting, cross-tenant `404` isolation, stale model artifact fallback, and disputed feedback exclusion.
- **Limitations:** Synthetic/curated dataset metrics are **not** clinical performance; live Supabase catalogue currently has `0` rows.
