# Phase 9.0 — Training Data & Model Experiment Plan (`PHASE_9_0_TRAINING_DATA_PLAN.md`)

## 1. Training Data Feasibility & Label Governance

Because live PostgreSQL currently contains `0` clinician-reviewed `prescription_review_events`, Phase 9.2 will bootstrap with a **reproducible, versioned synthetic + curated-catalogue pair dataset** (`med-rank-v1`) built from governed non-PHI catalogue entries, while keeping the pipeline ready for future de-identified, expert-reviewed clinician labels.

### Label Taxonomy
- `1` (**Positive**): Verified exact/equivalent candidate matching query's brand/generic, active ingredients, strength, and compatible formulation.
- `0` (**Hard Negative**):
  - Same name/brand, wrong strength (e.g., `500 mg` vs `850 mg`).
  - Same ingredient, wrong dosage form or route (e.g., `Tablet` vs `Injection`).
  - Same ingredient, wrong release characteristic (e.g., `IR` vs `ER/SR`).
  - Single-ingredient vs combination product sharing one ingredient.
  - Look-alike / sound-alike spelling distractor.
- `excluded`: Disputed or insufficiently specified pairs (never trained on as positive or negative).

### Leakage Prevention
- Group splits by **canonical medication identity** (`concept_id` / normalized ingredient set) so near-identical brand/spelling variants of the same drug never appear in both train and held-out test sets.

---

## 2. CPU-First Model Experiments (16 GB RAM, No GPU Required)

| Experiment | Model | Purpose | Key Metrics |
|---|---|---|---|
| **Exp A (Baseline)** | Existing weighted heuristic (`resolver/confidence.py`) | Reference benchmark to beat | Recall@1, Recall@5, MRR, NDCG@5, False-Match Rate, Brier, ECE |
| **Exp B (Linear)** | `scikit-learn` `LogisticRegression` | Transparent feature-weight baseline | Same + feature coefficients |
| **Exp C (Primary)** | `lightgbm` (`LGBMClassifier` / `LGBMRanker`) | Structured non-linear candidate ranking | Same + feature importance + coverage-risk curve |
| **Calibration** | Held-out `IsotonicRegression` / Platt scaling (`CalibratedClassifierCV`) | Convert raw ranking scores to calibrated probabilities | Brier score, ECE, reliability curve |

**Acceptance Gate:** LightGBM/Logistic Regression must outperform Exp A (heuristic baseline) on an independent held-out split without increasing dangerous false-match rate on hard negatives.
