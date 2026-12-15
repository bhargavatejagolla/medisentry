# Phase 9.0 — Architecture & Capability Audit (`PHASE_9_0_ARCHITECTURE.md`)

**Baseline Audited:** `main` at commit `4a3a2f9`  
**Scope:** Phases 9.0–9.4 Integrated Advanced Medication Intelligence Programme (9.0 Architecture & Data Readiness, 9.1 Medication Entity Intelligence, 9.2 ML Candidate Ranking & Calibration, 9.3 Medication Burden Intelligence, 9.4 Medication Knowledge Graph).

---

## 1. Existing Capability Matrix (Verified in Source)

| Area | Existing Module(s) | Status | Phase 9 Action |
|---|---|---|---|
| **Medication Resolver** | `backend/app/medications/resolver/` (`contracts.py`, `confidence.py`, `service.py`) | Implemented & tested | **Reuse & extend** candidate generation + feature outputs; replace uncalibrated heuristic with optional calibrated ML ranker |
| **Attribute & Strength Parsing** | `backend/app/medications/attributes/` (`strength_parser.py`, `product_comparator.py`, `unit_registry.py`, `terminology_terms.py`) | Implemented & tested | **Reuse** inside Phase 9.1 entity intelligence & combination-product decomposition |
| **Aliases & Search** | `backend/app/medications/aliases/service.py`, `search.py`, `terminology.py` | Implemented & tested | **Reuse** for 9.1 brand/generic mapping & 9.2 candidate generation |
| **Catalogue Governance & Ingestion** | `backend/app/medications/governance.py`, `ingestion/service.py`, `ingestion/adapters/` (`az_india_csv.py`, `medicine_248k_csv.py`, `drugsetu_live.py`, `openfda.py`, `dailymed.py`) | Implemented & tested | **Reuse** for governed ingestion into 9.4 Knowledge Graph & 9.2 catalogue snapshots |
| **Prescription Resolution** | `backend/app/prescriptions/resolution/` (`adapter.py`, `candidate_mapper.py`, `input_builder.py`, `policy.py`, `service.py`) | Implemented & tested | **Integrate** 9.1/9.2 structured entity & ML ranking outputs via shared contract |
| **Polypharmacy & Burden** | `backend/app/engine/polypharmacy.py` | Implemented & tested | **Extend** in Phase 9.3 with longitudinal timeline, ingredient duplication, complexity, and Beers/STOPP screening indicators |
| **Deterministic Safety Engine** | `backend/app/engine/safety.py`, `pipeline.py`, `prioritizer.py` | Implemented & tested | **Preserve as sole clinical safety authority** |
| **Evidence & AI Explainer** | `backend/app/intelligence/reference_retriever.py`, `prescription_explainer.py`, `safety_validator.py` | Implemented & tested | **Preserve**; connect 9.4 evidence edges in later stages |
| **HC-04 Competition Path** | `backend/app/h4/`, `dataset/new/H4_Medication_Safety_Checker/` | Isolated & passing | **Untouched** — never use for Phase 9 training or modify |

---

## 2. Target Integrated Architecture (9.0–9.4)

```
Prescription Text / Patient History / Governed Catalogue
   │
   ├──▶ [9.1] Medication Entity Intelligence (medications/entities/)
   │          Brands, Products, Concepts, Multi-Ingredient Composition, Abbreviations
   │
   ├──▶ [9.2] ML Candidate Ranking & Calibration (medications/intelligence/)
   │          Candidate Generation ─▶ Feature Pipeline ─▶ LogisticRegression / LightGBM
   │          ─▶ Isotonic/Platt Calibration ─▶ Contradiction Guard & Abstention
   │
   ├──▶ [9.4] Provenance-Aware Knowledge Graph (medications/graph/)
   │          PostgreSQL Graph Projection (Nodes, Evidence-Bearing Edges, Versioned Snapshots)
   │
   └──▶ [9.3] Medication Burden Intelligence (medications/burden/)
              Longitudinal Timeline, Ingredient Duplication, Complexity, Screening Criteria
   │
   ▼
Unified MedicationIntelligenceResult Contract (Shared IDs, Provenance, Uncertainty, Versions)
   │
   ▼
Deterministic Clinical Safety Engine (Authoritative) + Clinician Review Workspace
```

---

## 3. Coordinated Implementation Sequence

1. **9.0 (Current Gate):** Audit repository, live DB counts, licences, training-data feasibility, and freeze shared contracts (`MedicationIdentity`, `MedicationIntelligenceResult`).
2. **9.1 + 9.4 Foundations:** Build `medications/entities/` (9.1) and PostgreSQL `medications/graph/` schema/provenance layer (9.4) around the shared identity contract.
3. **9.2 ML Ranking & Calibration:** Generate feature vectors and governed candidate-pair datasets from 9.1 + 9.4; benchmark Heuristic vs Logistic Regression vs LightGBM on CPU (`scikit-learn`, `lightgbm`, `rapidfuzz` already installed in `backend/.venv`), calibrate probabilities, and enforce hard contradiction abstention.
4. **9.3 Medication Burden Intelligence:** Extend `engine/polypharmacy.py` into `medications/burden/` consuming 9.1 verified identities, 9.4 graph relationships, and longitudinal `patient_medications`.
5. **Unified Integration & Verification:** Connect 9.1–9.4 via one typed `MedicationIntelligenceResult` contract without duplicating resolvers or altering deterministic safety authority.
