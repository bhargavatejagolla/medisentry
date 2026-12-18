# MediSentry — 5-Seed Evaluation Report

**Methodology:** 5 independent patient-grouped 80/20 splits (`GroupShuffleSplit`, `seeds = [42, 7, 2026, 99, 123]`). In each split, all ML classifiers and Platt calibrators are fitted **strictly** on the 1,200 development patients and evaluated on the 300 completely unseen holdout patients using the official unmodified `evaluate.py`.

---

## 1. Before vs. After (5-Seed Unseen Holdout Aggregate)

| Metric | Baseline (`700d9d5`) | Improved (`feat/excellence`) | Delta |
|---|---:|---:|---:|
| **Primary Score** | `0.9390 ± 0.0173` | **`0.9669 ± 0.0143`** | **`+0.0279`** |
| **Worst-Split Primary Score** | `0.9168` | **`0.9437`** | **`+0.0269`** |
| **Best-Split Primary Score** | `0.9673` | **`0.9863`** | **`+0.0190`** |
| **Medication Resolution Accuracy** | `0.9939 ± 0.0014` | **`0.9976 ± 0.0009`** | **`+0.0037`** |
| **Serious Issue Recall** | `0.9677 ± 0.0086` | **`0.9991 ± 0.0018`** | **`+0.0314`** |
| **Near-Miss Recall** | `0.9746 ± 0.0315` | **`1.0000 ± 0.0000`** | **`+0.0254`** |
| **Precision (All Alerts)** | `0.9613 ± 0.0109` | **`0.9700 ± 0.0119`** | **`+0.0087`** |
| **Graded Recall** | `0.9761 ± 0.0049` | **`0.9977 ± 0.0022`** | **`+0.0216`** |
| **Alert-Fatigue Multiplier** | `0.9650 ± 0.0105` | **`0.9723 ± 0.0119`** | **`+0.0073`** |
| **Noise Alerts / Patient** | `0.0700 ± 0.0210` | **`0.0553 ± 0.0238`** | **`-0.0147`** |

---

## 2. Per-Seed Holdout Breakdown (Post-Fix)

| Seed | Holdout Patients | Primary Score | Resolution Accuracy | Serious Recall | Near-Miss Recall (Cases) | Precision |
|---:|---:|---:|---:|---:|---:|---:|
| 42 | 300 | 0.9682 | 0.9972 | 1.0000 | 1.0000 (13) | 0.9698 |
| 7 | 300 | 0.9863 | 0.9984 | 1.0000 | 1.0000 (20) | 0.9882 |
| 2026 | 300 | 0.9612 | 0.9978 | 1.0000 | 1.0000 (14) | 0.9644 |
| 99 | 300 | 0.9752 | 0.9961 | 1.0000 | 1.0000 (18) | 0.9754 |
| 123 | 300 | 0.9437 | 0.9984 | 0.9955 | 1.0000 (19) | 0.9521 |

---

## 3. Scope Distinction
- **Unseen Generalization (Primary Claim):** `0.9669 ± 0.0143` across 5 patient-grouped holdout splits (`reports/h4_repeated_holdout_summary.json`).
- **Hidden Test Submission (`submission/H4_predictions.csv`, `submission/H4_resolution.csv`):** `3,500` patients, `20,867` medication entries (`20,506` resolved), `5,857` alerts (`~1.67` alerts/patient). Hidden gold labels are unseen and never used for tuning.
