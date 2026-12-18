# MediSentry — Medication Resolution Excellence Audit (Phase C)

**Audit Date:** 2026-12-19  
**Scope:** Hybrid medication identity resolver (`backend/app/h4/resolver.py`, `backend/app/h4/ml_resolver.py`, `backend/app/h4/artifacts/h4_ml_resolver.joblib`).  
**Status:** **PASS**

---

## 1. Resolution Pipeline & Confidence-Gated Arbitration
1. **Non-drug & device exclusion:** `_NON_DRUG_HINTS` (notes, labs, monitoring, `pen needle`, `needles`, `syringe`, `lancet`) -> `non_drug` (`generics=()`).
2. **Stopped-medication detection:** `_STOPPED_RE` flags `stopped`/`discontinued`/`d/c`/`withheld`/`hold`/`omitted` without dropping identity tracking.
3. **Deterministic matching:** Exact longest-prefix (`exact` / `exact_combo`, `0.99`), explicit `+` / `/` / `-` combo splitting (`generic_combo`, `0.91–0.94`), trailing-dot prefix truncation (`prefix_truncated`, `0.90`), unambiguous consonant skeleton (`skeleton`, `0.86`), and Metaphone-boosted `rapidfuzz` (`fuzzy`, `>=0.74`).
4. **ML arbitration (`ml_hybrid` / `ml_non_drug`):**
   - `skeleton` (`0.86`) is **never** overwritten by ML.
   - `ml_non_drug` guards `unresolved` and `fuzzy` entries against non-drug prose (e.g., `"Plenty of oral fluids"`).
   - `ml_hybrid` overrides `fuzzy` **only** when `ml_pred.confidence >= 0.88` and `ml_pred.confidence > res.confidence + 0.05`.
   - Uncertain/unsupported tokens (`<0.45` calibrated drug threshold) remain `unresolved` (`generics=()`), never forced.

---

## 2. Quantitative Validation (`9,087` Train Entries + `5`-Seed Unseen Holdout)

| Metric | Value | Notes |
|---|---:|---|
| **5-Seed Unseen Holdout Resolution Accuracy** | **`0.9988 ± 0.0010`** | Min `0.9972`, Max `1.0000` (`reports/h4_repeated_holdout_summary.json`) |
| **Calibration (Single-Split Holdout, 1,771 entries)** | **ECE `0.0045` · Brier `0.0085`** | Platt `LogisticRegression` on 5-fold `GroupKFold` OOF margins |
| **Wrong Authoritative Drug Matches (`9,087` entries)** | **`6`** (`0.066%`) | Down from 55 across 5-seed holdout baseline |
| **False Authoritative Match on Non-Drug (`9,087` entries)** | **`0`** (`0.00%`) | `170/170` non-drug/device entries abstained (`105` `non_drug` + `65` `ml_non_drug`) |
| **Incorrect Abstentions (`9,087` entries)** | **`0`** (`0.00%`) | Zero true drugs wrongly dropped |
| **Human-Review Flagged (`confidence < 0.88`)** | **`595`** (`6.55%`) | Routed to pharmacist verification in clinical workflow |

### Method Distribution (`9,087` entries)
`exact`: `5,508` · `exact_combo`: `1,706` · `skeleton`: `595` · `ml_hybrid`: `518` · `fuzzy`: `369` · `generic_combo`: `178` · `non_drug`: `105` · `ml_non_drug`: `65` · `prefix_truncated`: `43`.

### Adversarial Regression Coverage (`backend/tests/unit/test_h4_pipeline.py` & `test_h4_ml_verification.py`)
Verified LASA pairs (`Metformin`/`Metoprolol`, `Losartan`/`Telmisartan`, `Glimepiride`/`Glibenclamide`), hyphenated combos (`monteleukast-LC`), near-miss typos (`niroxen`, `Eptos`, `Pracaa`), device consumables (`Insulin pen needles`, `5ml syringe`, `Glucometer strips`, `Lancet box`), empty/malformed inputs, and uncertain identity abstention.
