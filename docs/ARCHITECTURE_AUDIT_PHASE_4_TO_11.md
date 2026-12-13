# MediSentry — Comprehensive Architecture & Gap Audit (Phases 0–11)

**Audited commit baseline:** `0c059fb` (`main`)  
**Scope:** Backend (`backend/app/`), Database/Migrations (`backend/migrations/versions/`), Official H4 Pipeline (`backend/app/h4/`), Frontend (`frontend/`), and Test Suite (`backend/tests/`).

---

## 1. Existing Functionality Inventory

| Layer | Implemented Modules | Status |
| --- | --- | --- |
| **Core / Config / DB** | `backend/app/core/config.py`, `backend/app/db/base.py`, `backend/app/db/mixins.py`, `backend/app/db/session.py`, `backend/app/db/models/*` (49 ORM tables, Alembic revisions `0001`–`0014`) | Complete & live-migrated on Supabase |
| **Auth & Security (Phase 2)** | `backend/app/auth/*` (Supabase JWT/JWKS), `backend/app/authorization/*` (RBAC + patient-level access + `bind_rls_context`), `backend/app/storage/*`, `backend/app/audit/*` | Complete & RLS-enforced |
| **Patient Intelligence (Phase 3)** | `backend/app/api/patients.py`, `clinical.py`, `medications.py`, `reconciliation.py`, `documents.py`, `dashboard.py`, `assessments.py`, `alerts.py`, `audit.py`, `roles.py` | Complete |
| **Medication Intelligence (Phase 4.0–4.7)** | `backend/app/medications/terminology.py`, `ingestion/*` (A–Z CSV, openFDA, DailyMed, DrugSetu live, 248K supplementary), `attributes/*` (unit registry, strength/concentration parser, controlled form/route/release terms, `compare_products`), `aliases/*`, `search.py`, `backend/app/api/catalogue.py` | Core implemented; **4.8–4.13 remaining** |
| **Legacy / Pure-Python Safety Engine** | `backend/app/engine/{normalizer,resolver,reconciler,safety,polypharmacy,prioritizer,explainer,pipeline}.py` | Functional; needs Phase 5 expansion |
| **Official HC-04 Competition Pipeline** | `backend/app/h4/{reference,context,resolver,safety,pipeline}.py`, `backend/scripts/run_h4.py`, `submission/H4_predictions.csv`, `submission/H4_resolution.csv` | Hardened (`0.9423` train score, deterministic) |
| **Frontend (Phase 1 & 3)** | Next.js App Router (`frontend/`), clinical workspace, theme system, search palette, patient registry, reconciliation UI | Functional for Phase 1–3; needs Phase 4–8 UI |

---

## 2. Completed / Incomplete / Missing Matrix (Phase 4.8 → Phase 11)

| Phase | Target Capability | Current State | Gap / Next Action |
| --- | --- | --- | --- |
| **4.8** | Advanced Catalogue-Backed Resolver | `engine/resolver.py` uses in-memory `ReferenceData`; `h4/resolver.py` is competition-only | Connect `MedicationResolver` to DB catalogue (`medication_products`, `medication_concepts`, `medication_aliases`, `product_ingredient_strengths`) |
| **4.9** | Confidence Calibration & Ambiguity | Heuristic confidence in `resolver.py` | Calibrate confidence tiers, surface multi-candidate ambiguity & missing-attribute flags |
| **4.10–4.13** | Catalogue Governance, Versioning APIs, Clinician Alias/Attribute Review, Patient Integration | `MedicationCatalogueVersionRow` & review columns exist in ORM; no governance/review API endpoints yet | Add draft->validated->published->retired lifecycle service, clinician review endpoints for alias suggestions & attribute conflicts, and link patient medications to canonical `product_id`/`concept_id` |
| **5** | Advanced Clinical Safety Intelligence | `engine/safety.py` has basic DDI/renal/CI/duplicate; `h4/safety.py` implements H4 rules | Build modular Phase 5 engine (drug-ingredient interactions, combo duplication, cross-reactive allergies, calibrated risk prioritization, rule versioning) while keeping `h4/` isolated |
| **6** | Explainability & Clinician Review Workflow | Basic alert review & `explainer.py` exist | Add full evidence/provenance payload, review queue grouping, escalation/assignment |
| **7** | Continuous Monitoring & Longitudinal Risk Diff | `AssessmentMedicationSnapshotRow` exists; no Risk Diff engine yet | Implement Risk Diff engine comparing assessments, medication timelines, and reassessment triggers |
| **8** | AI & Prescription Intelligence (OCR + Extraction) | Private patient document storage exists; no OCR/extraction pipeline yet | Add OCR/layout extraction benchmark (PaddleOCR/Tesseract), structured prescription parser, and human verification workflow |
| **9** | Advanced AI, ML & Knowledge Graph | Not started | Benchmark LightGBM/XGBoost candidate ranking, isotonic calibration, PostgreSQL knowledge graph relations, grounded RAG evidence |
| **10–11** | Production Readiness & Hackathon Demo | `mypy` + `pytest` (`90 passed, 1 skipped`) + H4 evaluator passing | Add latency benchmarks, Docker/CI runbooks, end-to-end demo flows |

---

## 3. Technical Risks & Architectural Rules Observed

1. **Duplicate-Engine Risk**: `backend/app/h4/` and `backend/app/engine/` both perform resolution and safety checks. **Decision:** Keep `backend/app/h4/` strictly isolated for the official HC-04 competition rules/submission; evolve `backend/app/engine/` + `backend/app/medications/` for the full MediSentry platform.
2. **External API Latency & Licensing**: DrugSetu remains strictly live-lookup (`DrugSetuLiveAdapter`) and is blocked from persistent alias/catalogue writes.
3. **Clinical Safety Boundary**: Neither LLM prose (`groq_client.py`) nor supplementary datasets may invent interactions, override deterministic rules, or declare a medication list "safe".

---

## 4. Recommended Execution Sequence

1. **Phase 4.8–4.9**: DB-backed Advanced Medication Resolver + Confidence Calibration & Ambiguity API.
2. **Phase 4.10–4.13**: Catalogue Versioning & Governance (`draft -> validated -> published -> retired`), Clinician Review APIs for alias suggestions & attribute conflicts, and Patient Medication Workspace integration.
3. **Phase 5**: Modular Clinical Safety Intelligence Engine (keeping `app/h4/` untouched).
4. **Phase 6–7**: Explainable Review Queues + Longitudinal Medication Timeline & Risk Diff Engine.
5. **Phase 8–11**: OCR Prescription Pipeline, ML Candidate Ranking & Knowledge Graph, Production Hardening, and Live Hackathon Demo.
