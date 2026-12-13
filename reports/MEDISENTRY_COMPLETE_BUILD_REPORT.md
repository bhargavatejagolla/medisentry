# MediSentry — Complete Engineering & Architecture Build Report

**Product:** MediSentry — Clinical Medication Safety & Intelligence Platform  
**Repository:** `https://github.com/bhargavatejagolla/medisentry` (`main` branch)  
**Latest Verified Commit:** `2c3789b` (prior to this report commit)  
**Generated:** 2026-12-13  

---

## 1. Executive Summary

MediSentry was engineered across five major phases (**Phase 0 / HC-04 Competition Pipeline** and **Phases 1–5 Full-Stack Clinical Product Platform**) into an auditable, multi-tenant, evidence-governed medication safety platform while preserving **100% isolation** for the official HC-04 competition pipeline (`backend/app/h4/`).

### Key Principles Enforced Throughout
- **Official data for competition (`backend/app/h4/`):** Reproducible `0.9423` train primary score; external product knowledge never leaks into HC-04 inference.
- **Governed evidence for product (`backend/app/clinical/`):** Only approved clinical rules backed by approved sources and approved evidence records with matching `applicable_concepts` can produce authoritative drug–drug interaction findings.
- **Deterministic safety core:** No LLM makes authoritative interaction, allergy, pregnancy, renal, or dosing decisions (`GROQ_ENABLED` is off by default and strictly bounded to optional prose formatting).
- **Explicit uncertainty & no misleading safe-state claims:** Unresolved medications, `unknown` allergy/pregnancy states, stale (>90-day) observations, contradictory records, and partial evaluator failures are surfaced explicitly.
- **Database-enforced security:** Organization-scoped RBAC, patient-level `read`/`write`/`manage` access checks, PostgreSQL Row Level Security (RLS), append-only audit/review histories, and optimistic concurrency control (`alerts.version`).

---

## 2. Technology Stack

### Backend (`backend/pyproject.toml`)
| Layer | Technology | Version / Constraint | Purpose |
|---|---|---|---|
| **Runtime** | Python | `>=3.12` | Core backend runtime |
| **Web Framework** | FastAPI + Uvicorn | `fastapi>=0.115`, `uvicorn[standard]>=0.32` | REST APIs, dependency-injected RBAC & RLS |
| **Validation** | Pydantic & Pydantic Settings | `pydantic>=2.9`, `pydantic-settings>=2.6` | Request/response schemas & environment config |
| **ORM & Migrations** | SQLAlchemy + Alembic + Psycopg | `sqlalchemy>=2.0`, `alembic>=1.13`, `psycopg[binary]>=3.2` | 55+ clinical ORM tables & 18 versioned migrations (`0001`–`0017`) |
| **Database & Auth** | Supabase (PostgreSQL + Auth + Storage) | `supabase>=2.9`, `PyJWT[crypto]>=2.10`, `python-jose>=3.3` | Managed PostgreSQL, JWKS JWT verification, private document storage, RLS |
| **Matching & Data** | RapidFuzz, Jellyfish, Pandas, NumPy | `rapidfuzz>=3.10`, `jellyfish>=1.1`, `pandas>=2.2`, `numpy>=2.1` | Fuzzy/phonetic medication identity resolution & dataset ingestion |
| **HTTP Client** | HTTPX | `httpx>=0.27` | External catalogue adapters (openFDA, DailyMed, DrugSetu) & TestClient |
| **Optional Prose** | Groq SDK | `groq>=0.11` | Disabled by default (`GROQ_ENABLED=false`) |
| **Quality Gates** | Mypy (strict), Pytest, Ruff | `mypy>=1.11`, `pytest>=8.3`, `ruff>=0.7` | Strict static typing (102 files), 113 passing tests |

### Frontend (`frontend/package.json`)
| Layer | Technology | Version | Purpose |
|---|---|---|---|
| **Framework** | Next.js (App Router + Turbopack) + React | `next ^16.5.1`, `react ^19.3.1` | Server/client clinical workspace |
| **Language** | TypeScript | `^5.7.0` (`strict`) | Type-safe UI & API contracts |
| **Data & Validation** | TanStack Query + Zod | `@tanstack/react-query ^5.62.0`, `zod ^3.24.0` | Server-state caching & runtime API response validation |
| **UI & Styling** | Tailwind CSS + Radix UI + Lucide + Framer Motion | `tailwindcss ^4.0.0`, `lucide-react ^1.89.0` | Accessible design tokens, dialogs, tooltips, SVG relationship graph |
| **Auth SSR** | Supabase SSR & JS Client | `@supabase/ssr ^0.7.0`, `@supabase/supabase-js ^2.90.0` | Email/password auth, session refresh, JWT forwarding |

---

## 3. Phase-by-Phase Build Breakdown

### Phase 0 & Official HC-04 Competition Pipeline
- **Commits:** `804b11b`, `0c059fb`
- **Scope:** Built the isolated competition medication safety pipeline in `backend/app/h4/` and runner `backend/scripts/run_h4.py` against the official HC-04 dataset (`dataset/new/H4_Medication_Safety_Checker/`).
- **Results:** Reported `0.9423` train primary score; generated `submission/H4_predictions.csv` and `submission/H4_resolution.csv` deterministically without training-label leakage.

### Phase 1 (1.0–1.11) — Clinical Product Design System & Frontend Foundation
- **Docs:** `docs/FRONTEND_AUDIT.md`, `docs/design-system.md`, `docs/navigation-architecture.md`, `docs/search-architecture.md`, `docs/notifications-and-profile.md`, `docs/theme-system.md`, `docs/dashboard.md`, `docs/feedback-system.md`, `docs/phase-1-release.md`
- **Delivered:**
  - **1.0–1.2:** Frontend audit, dark/light clinical design tokens, Radix + Tailwind UI primitive library (`Button`, `Input`, `Badge`, `Card`, `Dialog`, `SeverityBadge`).
  - **1.3–1.4:** Collapsible clinical workspace shell, mobile drawer, route-aware navigation (`frontend/lib/navigation.ts`).
  - **1.5–1.7:** Global command-palette search (`Ctrl+K` / `Cmd+K`) backed by real `/patients` data, local notification center, profile menu, and 3-mode theme system (Light / Dark / System).
  - **1.8–1.11:** Real database-backed dashboard summary, shared skeletons/error panels/toasts, custom 404, responsive 320px–1920px layout, and accessibility pass.

### Phase 2 (2.0–2.11) — Supabase PostgreSQL, Migrations, Auth, RBAC, RLS & Audit
- **Docs:** `docs/DATABASE_BLUEPRINT.md`, `docs/DATABASE_SECURITY_AUDIT.md`, `docs/PHASE-2.3-ORM-FOUNDATION.md`, `docs/PHASE-2.3.5-2.3.7-CLINICAL-ORM-INTEGRATION.md`, `docs/PHASE-2.4-ALEMBIC-MIGRATIONS.md`, `docs/PHASE-2.5-SUPABASE-AUTHENTICATION.md`, `docs/PHASE-2.6-ROLES-AND-PERMISSIONS.md`, `docs/PHASE-2.7-2.8-PATIENT-AUTHORIZATION-AND-RLS.md`, `docs/PHASE-2.9-2.11-STORAGE-AUDIT-SECURITY-INTEGRATION.md`
- **Migrations:** `0001_legacy_schema_baseline.py`, `526cae5891a2_expand_clinical_orm_schema.py`, `0003_roles_permissions_catalogue.py`, `0004_patient_access_rls.py`, `0005_private_storage_audit_hardening.py`
- **Delivered:**
  - **2.1–2.4:** Connected live Supabase PostgreSQL, built modular SQLAlchemy 2.0 ORM (`GUID` native UUID on Postgres / canonical string on SQLite, no accidental cascading deletes on clinical history), and replaced `create_all()` with Alembic migrations.
  - **2.5:** Integrated Supabase Auth (JWKS verification + caching in FastAPI, Next.js login/signup/callback/session refresh).
  - **2.6–2.8:** Database-backed RBAC (15 permissions across `organization_admin`, `clinician`, `reviewer`, `platform_admin`), explicit `patient_access` (`read` / `write` / `manage`) + care-team assignments, and PostgreSQL RLS policies.
  - **2.9–2.11:** Private patient document storage policies and append-only `AuditEventRow` logging.

### Phase 3 (3.0–3.12) — Patient Domain, Clinical Context & Medication Reconciliation
- **Docs:** `docs/phase-3/PHASE-3.0-EXISTING-SYSTEM-AUDIT.md` through `PHASE-3.10-3.12-PATIENT-WORKSPACE-ACCEPTANCE.md`
- **Migrations:** `0006_patient_identity_registry.py`, `0007_clinical_context_history.py`, `0008_medication_lifecycle_provenance.py`, `0009_reconciliation_workflow.py`
- **Delivered:**
  - **3.2–3.3:** Patient registration, DOB/age calculation, organization-scoped identifiers, duplicate detection, soft archive/restore.
  - **3.4–3.5:** Structured `PatientConditionRow`, `PatientAllergyRow`, `ClinicalObservationRow`, `PatientEncounterRow`, explicit `allergy_status` (`unknown` vs `no_known_allergies` vs `known_allergies`) and `pregnancy_status` (`unknown` vs `pregnant` vs `not_pregnant` vs `not_applicable`).
  - **3.6–3.9:** Full patient medication CRUD, lifecycle states (`active`, `discontinued`, `on_hold`, `unknown`, `historical`), discontinuation reasons, provenance, and clinician-reviewed medication reconciliation sessions.
  - **3.10–3.12:** Connected Next.js patient workspace (`/patients`, `/patients/[id]`) with debounced search, clinical tabs, and end-to-end integration tests.

### Phase 4 (4.0–4.20) — Medication Identity Intelligence & Canonical Catalogue
- **Docs:** `docs/phase-4/` (`PHASE-4.0-4.1-MEDICATION-INTELLIGENCE-ARCHITECTURE.md`, `REFERENCE_INGESTION_PIPELINE.md`, `UNIFIED_MEDICATION_INTELLIGENCE_API.md`, `MEDICATION_ATTRIBUTES_AND_ALIASES.md`, `PHASE_4_20_RELEASE_HARDENING.md`)
- **Migrations:** `0010_medication_catalogue_architecture.py` through `0015_identity_reviews.py`
- **Commits:** `4971052`, `b2794e4`, `9369437`, `53be525`
- **Delivered:**
  - Versioned canonical medication catalogue (`ingredients`, `concepts`, `products`, `strengths`, `dosage_forms`, `routes`, `release_characteristics`, `aliases`, `terminology_mappings`).
  - Staged, validated ingestion pipeline (`backend/scripts/ingest_datasets.py`) supporting A–Z India CSV, 248K supplementary medicine dataset, openFDA, DailyMed, and DrugSetu lookup boundaries without overwriting source provenance.
  - Advanced multi-stage resolver with calibrated confidence, ambiguity detection, therapeutic interchangeability comparison, persistent clinician identity reviews (`/medications/reviews`), and `/medications` UI explorer.

### Phase 5 (5.0–5.12 + 5-W) — Clinical Safety Intelligence, Governance & Clinician Experience
- **Docs:** `docs/phase-5/PHASE_5_AUDIT.md`, `docs/phase-5/PHASE_5A_FOUNDATION_AUDIT.md`
- **Migrations:** `0016_clinical_evidence_and_interactions.py`, `0017_review_history_and_rls.py`
- **Commits:** `8bd47c3`, `cc1cfb6`, `e84bcff`, `8334268`, `c6e6d91`, `438bdc4`, `70871b0`, `2c3789b`
- **Subphases Completed:**
  - **5.0–5.1:** Shared clinical contracts (`backend/app/clinical/contracts.py`), governed `ClinicalSourceRow`, `ClinicalEvidenceRegistryRow`, `ClinicalRuleRow`, `DrugInteractionRuleRow`, and RBAC-protected `/clinical/sources`, `/clinical/evidence`, `/clinical/evidence/{id}/approve|retire` APIs (`backend/app/clinical/evidence.py`, `backend/app/api/clinical_intelligence.py`).
  - **5.2 & 5.2-H:** Ingredient-aware DDI engine (`backend/app/clinical/interactions.py`) expanding combination products per entry, preventing self-interactions, separating demo seeding (`auto_approve=False` by default) from approved knowledge, enforcing source + locator + `applicable_concepts` provenance, and flagging manual workspace inputs as `user_supplied_unverified` (`0.0` confidence).
  - **5.3:** Advanced Duplicate Therapy Intelligence (`backend/app/clinical/duplicates.py`, `POST /clinical/duplicates/evaluate`) distinguishing exact ingredient, strength variants, combination overlap, therapeutic class candidates, intentional combinations (e.g., DAPT), prescriber/source attribution, and cumulative daily dose ceilings.
  - **5.4:** Patient-Specific Clinical Context Engine (`backend/app/clinical/context.py`, `GET /clinical/patients/{id}/context`) distinguishing `unknown`/`unverified`/`refuted`/`confirmed`, active vs inactive diagnoses, 90-day observation staleness, and contradictory data.
  - **5.5:** Context-aware Renal & Dose Safety (`backend/app/clinical/renal.py`, `POST /clinical/renal/evaluate`) checking eGFR contraindications, renal daily dose ceilings, missing eGFR warnings, and stale eGFR propagation.
  - **5.6:** Patient-Specific Contraindications (`backend/app/clinical/contraindications.py`) covering ingredient/combo allergy matching, explicit beta-lactam and aspirin–NSAID cross-reactivity, unverified vs refuted allergies, pregnancy states, pediatric/geriatric age rules, weight-adjusted paracetamol ceilings, and active-condition contraindications.
  - **5.7:** Polypharmacy & Monitoring Intelligence (`backend/app/clinical/polypharmacy.py`) reporting active medication/class burden and shared monitoring requirements descriptively.
  - **5.8–5.9:** Explainable 6-dimension prioritization (`backend/app/clinical/engine/prioritizer.py`: `P1_critical`–`P4_advisory`) and unified deterministic orchestrator (`backend/app/clinical/engine/orchestrator.py`) with `triggered` / `not_triggered` / `skipped` / `failed` traces and explicit `partial_incomplete` handling on evaluator failure.
  - **5.10–5.12 & 5-W:**
    - Full alert review state machine (`open`, `acknowledged`, `escalated`, `resolved`, `dismissed`, `reopen`) with patient `write` access, `expected_version` optimistic concurrency (`409 Conflict`), structured append-only `AlertReviewRow` (`previous_status`, `new_status`, `reason`, `note`, `reviewer_role`), and PostgreSQL append-only RLS policies.
    - Assessment APIs (`GET /assessments/{id}/findings`, `GET /assessments/{id}/evidence`, `GET /assessments/compare` with cross-patient rejection and version/change diffing).
    - Immutable medication + full clinical context snapshots in `AssessmentMedicationSnapshotRow` and `assessments.summary_json`, distinguishing `governed_clinical_evidence` from `engine_generated_explanation`.
    - Connected Next.js UI: `/safety` (Interaction, Duplicate & Renal Evaluator + Evidence Registry) and `/assessments/[id]` (Context & Data Quality panel, Polypharmacy & Monitoring panel, interactive SVG `RelationshipGraph`, Assessment Comparison selector, and expandable `AlertCard` with review history timeline).

---

## 4. Database Migration Inventory (`backend/migrations/versions/`)

1. `0001_legacy_schema_baseline.py` — Legacy 4-table baseline
2. `526cae5891a2_expand_clinical_orm_schema.py` — Multi-tenant clinical ORM expansion
3. `0003_roles_permissions_catalogue.py` — RBAC roles, permissions & seed catalogue
4. `0004_patient_access_rls.py` — Patient-level authorization & PostgreSQL RLS
5. `0005_private_storage_audit_hardening.py` — Private document storage & append-only audit hardening
6. `0006_patient_identity_registry.py` — Patient identifiers, soft-archive & creator access
7. `0007_clinical_context_history.py` — Conditions, allergies, observations & encounters
8. `0008_medication_lifecycle_provenance.py` — Medication lifecycle & change provenance
9. `0009_reconciliation_workflow.py` — Medication reconciliation sessions & decisions
10. `0010_medication_catalogue_architecture.py` — Versioned medication catalogue tables
11. `0011_medication_terminology_standards.py` — Terminology systems & external mappings
12. `0012_reference_data_ingestion.py` — Staged dataset ingestion batches & source records
13. `0013_attributes_and_aliases.py` — Dosage forms, routes, strengths & alias governance
14. `0014_supplementary_248k_and_search.py` — 248K supplementary profiles & pg_trgm search indexes
15. `0015_identity_reviews.py` — Persistent clinician medication identity reviews
16. `0016_clinical_evidence_and_interactions.py` — Governed sources, evidence registry, rules, DDI rules & RLS
17. `0017_review_history_and_rls.py` — Alert `version`, structured `alert_reviews`, and append-only RLS

---

## 5. Verification Status (Latest Observed Results)

| Check | Command | Result |
|---|---|---|
| **Backend Strict Typecheck** | `cd backend && .venv\Scripts\python.exe -m mypy app` | Passed (`Success: no issues found in 102 source files`) |
| **Backend Test Suite** | `cd backend && .venv\Scripts\python.exe -m pytest -q` | `113 passed, 1 skipped` |
| **Frontend Typecheck & Build** | `cd frontend && npm run typecheck && npm run build` | Passed (`tsc --noEmit` + Next.js 16.5.1 production build across all 10 routes including `/safety` and `/assessments/[id]`) |
| **Live Supabase Migrations** | `alembic upgrade head` + `alembic check` | Applied through `0017_review_history_and_rls`; `No new upgrade operations detected` |
| **Live Supabase RLS Catalog Check** | `pg_class.relrowsecurity` query | Confirmed `True` for `alert_reviews`, `alerts`, `patients`, `clinical_sources`, `clinical_evidence_registry`, `clinical_rules`, `drug_interaction_rules` |

### Documented Scope & Limitations
- Automated backend tests run against SQLite in-memory databases; live multi-user JWT PostgreSQL RLS queries against Supabase were not separately executed inside pytest.
- Built-in demonstration fixtures and curated product-layer rules require formal clinical governance review and independent gold-standard benchmarking before any production clinical claims are made.
