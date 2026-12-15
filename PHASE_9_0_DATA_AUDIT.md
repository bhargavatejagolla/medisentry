# Phase 9.0 — Medication Catalogue & Data Audit (`PHASE_9_0_DATA_AUDIT.md`)

**Audit Date:** 2026-12-15  
**Database Queried:** Live Supabase PostgreSQL (`DATABASE_URL`)

---

## 1. Live PostgreSQL Catalogue & Review Counts (Measured)

| Table | Row Count | Notes |
|---|---:|---|
| `medication_catalogue_versions` | `0` | Schema ready; no catalogue snapshot imported into live DB yet |
| `medication_ingredients` | `0` | Schema ready |
| `medication_concepts` | `0` | Schema ready |
| `medication_concept_ingredients` | `0` | Schema ready |
| `medication_products` | `0` | Schema ready |
| `medication_aliases` | `0` | Schema ready |
| `patient_medications` | `0` | Schema ready |
| `prescription_medication_drafts` | `0` | Schema ready |
| `prescription_review_events` | `0` | Schema ready |

> **Honest Finding:** Because the live PostgreSQL catalogue currently has `0` ingested rows, **no live clinical review labels or live catalogue statistics exist yet**. Phase 9.1–9.2 development must first ingest governed reference records (e.g., open-licensed / permitted CSV fixtures or staged adapters) into a versioned catalogue snapshot before training or evaluating candidate-ranking models.

---

## 2. Installed Python ML & Matching Environment (`backend/.venv`)

| Package | Installed | Role in Phase 9 |
|---|---|---|
| `scikit-learn` | `True` | Logistic Regression baseline, Platt/Isotonic calibration, Brier score, metrics |
| `lightgbm` | `True` | Primary CPU gradient-boosted candidate ranker |
| `rapidfuzz` | `True` | Candidate generation & string similarity features |
| `numpy` / `pandas` / `scipy` | `True` | Feature engineering & statistical evaluation |
| `xgboost` | `False` | Not installed; LightGBM + scikit-learn cover CPU experiments without new deps |

---

## 3. Existing Resolver & Heuristic Confidence Audit

- **`backend/app/medications/resolver/confidence.py`:**
  - Computes a weighted heuristic: `0.38 * text_similarity + 0.20 * ingredient_compatibility + 0.16 * strength_compatibility + 0.12 * formulation_compatibility + 0.14 * alias_bonus`, multiplied by `0.65` on `has_contradictions`, and capped at `0.84` for `fuzzy_candidate` / `phonetic_candidate`.
  - **Distinction:** Despite the field name `calibrated_confidence`, this is a **deterministic weighted heuristic**, **not** a statistically calibrated probability (no held-out Platt scaling or isotonic regression, no Brier score or ECE measurement). Phase 9.2 will introduce true held-out calibration.
- **`backend/app/medications/resolver/contracts.py`:**
  - Supports 5 outcomes: `confirmed_automatically`, `candidate`, `ambiguous`, `unmatched`, `rejected`.
  - `confirmed_automatically` requires `_AUTO_CONFIRM_METHODS` (`exact_product`, `exact_concept`, `exact_ingredient`, `verified_alias`), score `>= 0.88`, and no contradictions/mismatches.

---

## 4. Local Datasets on Disk

- `dataset/new/H4_Medication_Safety_Checker/` — **Official HC-04 competition dataset.** Strictly off-limits for Phase 9 ML training or validation.
- `dataset/reference/` & `dataset/samples/` — Not populated in workspace.
