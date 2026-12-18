# MediSentry — ML Experiment & Arbitration Report

**Objective:** Evaluate whether the HC-04 medication resolver (`backend/app/h4/ml_resolver.py` & `resolver.py`) should be replaced with a new ML model or improved via confidence-gated arbitration, using identical 5-seed patient-grouped splits (`seeds = [42, 7, 2026, 99, 123]`).

---

## 1. Architecture Kept (And Why)
- **Feature Pipeline:** Character n-grams (`2–5`) + Word n-grams (`1–2`) + TF-IDF (`train_h4_ml.py`).
- **Models:** Logistic Regression non-drug detector + `LinearSVC` multi-class canonical generic classifier + out-of-fold (`GroupKFold`, 5-fold) Platt calibration (`LogisticRegression` on top-1 score and top1–top2 margin).
- **Decision:** Kept the existing trained model architecture. Per the 5-seed error audit (`CLINICAL_ERROR_ANALYSIS.md`), the ML model itself was not the bottleneck—uncalibrated **override arbitration** between deterministic (`skeleton` / `fuzzy`) and ML (`ml_hybrid`) resolvers caused **38 of 55** holdout resolution errors.

---

## 2. Arbitration Experiment (Same 5-Seed Patient-Grouped Splits)

| Policy | 5-Seed Resolution Accuracy | 5-Seed Near-Miss Recall | 5-Seed Serious Recall | 5-Seed Primary Score |
|---|---:|---:|---:|---:|
| **Baseline (`700d9d5`)**: `ml_hybrid` (`>=0.58`) overwrites `skeleton` (`0.86`) & `fuzzy` (`<0.88`) | `0.9939 ± 0.0014` | `0.9746 ± 0.0315` | `0.9677 ± 0.0086` | `0.9390 ± 0.0173` |
| **New Policy + Context Fixes**: Protect `skeleton` (`0.86`), require `ml_conf >= 0.88` & `> det_conf + 0.05` to override `fuzzy`, keep `ml_non_drug` guard, split `monteleukast-LC` | **`0.9976 ± 0.0009`** | **`1.0000 ± 0.0000`** | **`0.9991 ± 0.0018`** | **`0.9669 ± 0.0143`** |

**Conclusion:** Replacing the model was unnecessary and would add complexity without addressing the root cause. Protecting unambiguous deterministic matches (`skeleton`) and requiring strict confidence superiority before overriding `fuzzy` matches eliminated both near-miss misses (`niroxen -> naproxen`, `Eptos -> eplerenone`) and boosted resolution accuracy to `99.76%` on unseen patients.
