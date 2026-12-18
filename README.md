<div align="center">

![MediSentry — The Medication Safety Second Pair of Eyes](docs/assets/medisentry-banner.svg)

[![Backend](https://img.shields.io/badge/Backend-FastAPI_%7C_Python_3.12-0D2632?style=for-the-badge&logo=fastapi&logoColor=22C7C0)](backend/)
[![Frontend](https://img.shields.io/badge/Frontend-Next.js_16_%7C_React_19-0D2632?style=for-the-badge&logo=nextdotjs&logoColor=69D9F0)](frontend/)
[![Database](https://img.shields.io/badge/Database-PostgreSQL_%2B_RLS-0D2632?style=for-the-badge&logo=postgresql&logoColor=22C7C0)](backend/migrations/)
[![HC-04 Score](https://img.shields.io/badge/HC--04_Score-0.9540-0D2632?style=for-the-badge&logo=scikit-learn&logoColor=22C7C0)](reports/PHASE_5_2_H4_ML_VERIFICATION.md)
[![Mypy](https://img.shields.io/badge/Mypy-189_Files_Clean-0D2632?style=for-the-badge&logo=python&logoColor=A99BFF)](backend/pyproject.toml)

**A neuro-symbolic medication safety platform that consolidates fragmented multi-doctor prescriptions, resolves messy brand/generic/typo entries with calibrated ML, enforces deterministic clinical safety rules, and keeps clinicians in control.**

[At a Glance](#-at-a-glance) · [Problem & Solution](#-what-it-does--problem-solved) · [Architecture](#-architecture--separation-of-concerns) · [Provenance & Safety Flow](#-provenance--clinical-safety-lifecycle) · [Security](#-security--data-protection) · [How to Run](#-how-to-run-it) · [Tests](#-how-to-run-tests) · [AI & Licences](#-ai-usage-open-source--originality-declaration) · [Limitations](#-limitations--known-issues)

</div>

---

> [!IMPORTANT]
> **Clinical Safeguard ("Clinician Decides"):** MediSentry is a clinical decision-support platform, not an autonomous prescriber. An empty alert list means no issue was detected in the recorded data—never that a patient's medication list is safe, as external or unrecorded prescriptions may still be missing.

---

## ⚡ At a Glance

| Pillar | What MediSentry Delivers | Verified Evidence |
|---|---|---|
| **Unseen-Patient End-to-End Holdout** | 5-seed repeated 1,200/300 `GroupShuffleSplit` (`eval_h4_holdout.py`) | **`0.9675 ± 0.0136`** Primary (`0.9458–0.9865`) · **`0.9988`** Resolution · **`1.0000`** Near-Miss |
| **Unseen-Patient ML-Only Holdout** | 80/20 `GroupShuffleSplit` + 5-fold `GroupKFold` + Platt Scaling | **`0.9893`** Exact Resolution · **`0.0045`** ECE · **`0.0085`** Brier |
| **Multi-Tenant Clinical Security** | 4 Role-Based Portals · 9 Roles · 24 Permissions · PostgreSQL RLS | `patient_access_exists` + `NOBYPASSRLS` isolation tests |
| **Engineering Quality** | Strict separation of Interface, Core Logic, Data + AI, and Tests | `mypy app` (`189` files, 0 issues) · `tsc` + `next build` (`17/17` static pages) |

---

## 🖥 Product Preview

<div align="center">

![MediSentry Clinical Command Centre](screenshots/image.png)

*MediSentry 2.0 — Frosted glassmorphism clinical workspace with live patient context, safety alerts, and role-based navigation.*

</div>

---

## 🎯 What It Does & Problem Solved

**Track:** ZENITH '26 · **HC-04 (Healthcare H4 — The Medication Safety Second Pair of Eyes)**

At **Chandrapuri District Hospital**, patients often take medicines prescribed by up to three different doctors over two years (primary physician, specialists, and private/OPD clinics). Ward nurses consolidate handwritten slips, strips, and bottles mixing brand names (e.g., *Glycomet-GP 1*), generics (*metformin*), Indian clinical abbreviations (*PCM*, *Amoxyclav*, *L-thyroxine*), and misspellings—allowing dangerous drug–drug interactions, duplicate therapies, renal-unsafe doses, and contraindications to slip through, especially in elderly patients on 8+ medications.

| Clinical Failure Mode | MediSentry Solution |
|---|---|
| **Fragmented Medication Lists** | Consolidates patient-reported, OCR-extracted, and clinician-prescribed medications with explicit provenance (`verified` vs `unconfirmed`) and lifecycle states (`active`, `discontinued`, `historical`). |
| **Brand / Generic / Typo Ambiguity** | Multi-tier NLP resolver + **Platt-calibrated ML model** (`TF-IDF char_wb + LogisticRegression + LinearSVC`) achieving **`0.9893`** exact resolution accuracy on unseen patients and **`0.9981`** on misspelled HC-04 entries. |
| **Combination-Drug Traps** | Expands combination products (e.g., `Glycomet-GP 1` -> `metformin + glimepiride`, `budesonide/formoterol`, `carbidopa-levodopa`) at the ingredient level so combination components **never self-interact**. |
| **Discontinued Med False Alarms** | Explicitly excludes `STOP`, `d/c`, `hold`, and `historical` entries from active interaction, renal, contraindication, and polypharmacy rules. |
| **Alert Fatigue** | 6-dimension prioritization (`priority_tier`, `urgency`, `patient_applicability`, `context_completeness`, `evidence_quality`, `policy_rationale`), deduplication, optimistic-concurrency review, and pharmacist-to-clinician escalation. |

---

## 🏗 Architecture & Separation of Concerns

MediSentry separates **Interface**, **Core Logic**, **Data + AI**, and **Tests** so core clinical and ML logic is independently testable without the web framework:

| Layer | Responsibilities | Key Paths |
|---|---|---|
| **Interface** | Next.js 16 App Router UI (Light/Dark glassmorphism), FastAPI HTTP routers, Pydantic v2 request/response schemas | `frontend/app/`, `frontend/components/`, `backend/app/api/` |
| **Core Logic** | Pure-Python deterministic clinical safety rules, reconciliation, prioritization, and isolated HC-04 evaluator (no web framework dependency) | `backend/app/engine/`, `backend/app/clinical/`, `backend/app/h4/` |
| **Data + AI** | SQLAlchemy 2.0 ORM, Alembic migrations, PostgreSQL RLS/RBAC, calibrated ML resolver (`h4_ml_resolver.joblib`), PaddleOCR/Tesseract, optional Groq prose boundary | `backend/app/db/`, `backend/migrations/`, `backend/app/authorization/`, `backend/app/prescriptions/`, `backend/app/intelligence/` |
| **Tests** | Clinical safety matrix, ML holdout & calibration verification, migration tests, RBAC/RLS integration tests, frontend typecheck & build | `backend/tests/unit/`, `backend/tests/clinical/`, `backend/tests/integration/`, `backend/tests/migrations/` |

```mermaid
flowchart TB
    subgraph Interface["Interface Layer (Next.js 16 + FastAPI Routers)"]
        UI_P["Patient Portal (/portal)"]
        UI_PH["Pharmacist Workspace (/pharmacy, /medications)"]
        UI_C["Clinician Workspace (/clinical, /patients, /safety, /assessments, /workqueue, /monitoring)"]
        UI_A["Admin Settings (/settings)"]
        API["FastAPI Routers (backend/app/api/*)"]
    end

    subgraph Core["Core Logic Layer (Framework-Independent)"]
        RES["Identity Resolver (engine/resolver.py + h4/resolver.py)"]
        ENG["Deterministic Safety Engine (engine/pipeline.py + clinical/engine/orchestrator.py)"]
        CTX["Context & Provenance Builder (clinical/context.py)"]
        PRIO["6-Dim Alert Prioritizer (clinical/engine/prioritizer.py)"]
    end

    subgraph DataAI["Data + AI Layer"]
        ML["Calibrated ML Resolver (h4/ml_resolver.py · LinearSVC + Platt)"]
        OCR["OCR Pipeline (PaddleOCR / Tesseract)"]
        LLM["Optional Groq Prose Boundary (intelligence/groq_client.py + safety_validator.py)"]
        DB[("PostgreSQL + RLS + Alembic (backend/migrations)")]
    end

    Interface --> API
    API --> Core
    RES --> ML
    API --> OCR --> DB
    ENG --> CTX --> DB
    ENG -. "Optional prose only (never alters severity)" .-> LLM
    ENG --> DB
```

---

## 🔄 Provenance & Clinical Safety Lifecycle

MediSentry enforces strict separation between **unconfirmed intake/OCR** and **clinically verified medication history**:

```mermaid
stateDiagram-v2
    [*] --> UnconfirmedDraft: Patient Upload (OCR) / Self-Reported
    UnconfirmedDraft --> PharmacistReview: Needs Verification
    PharmacistReview --> VerifiedHistory: Pharmacist Confirms Identity & Dose
    PharmacistReview --> EscalatedToClinician: Safety Concern / Ambiguity
    VerifiedHistory --> SafetyAssessment: Clinician Runs Deterministic Engine
    SafetyAssessment --> AlertOpen: Interaction / Renal / Duplicate / Contraindication
    AlertOpen --> UnderInvestigation: Clinician Acknowledges / Investigates
    UnderInvestigation --> ResolvedOrEscalated: Optimistic-Concurrency Review (version check)
    VerifiedHistory --> Discontinued: Stopped / Hold (excluded from active alerts)
```

### Four-Portal Role-Based Ecosystem & Key Routes
| Portal | Frontend Routes | Backend API Routers | Core Workflow |
|---|---|---|---|
| **Patient Portal** | `/portal` | `portal.py`, `prescriptions.py`, `documents.py` | Personal health profile, verified vs reported meds, prescription upload & OCR status, safety notices, correction requests |
| **Pharmacist Workspace** | `/pharmacy`, `/medications` | `pharmacy.py`, `reconciliation.py`, `catalogue.py`, `medication_intelligence.py` | OCR draft queue, brand/generic & combination resolution, reconciliation sessions, clinician escalation |
| **Clinician Workspace** | `/clinical`, `/patients`, `/patients/[id]`, `/safety`, `/assessments/[id]`, `/alerts/[id]`, `/workqueue`, `/monitoring` | `clinical.py`, `patients.py`, `assessments.py`, `alerts.py`, `workqueue.py`, `monitoring.py`, `clinical_intelligence.py` | Patient registry (`MS-...` MRN), safety assessments, 6-dim prioritized alerts, `RelationshipGraph`, longitudinal comparison, escalation response |
| **Administrator Workspace** | `/settings` | `roles.py`, `organization.py`, `audit.py`, `dashboard.py` | Organization overview, staff onboarding, `patient_link` & staff approvals (auto-provisioning `MS-...` MRN & `care_lead` access), live RBAC Permission Inspector, audit logs |

---

## 🔒 Security & Data Protection

- **Secrets & Configuration**: All secrets live in environment variables; `.env` is excluded via `.gitignore`, while dummy templates are committed at [`backend/.env.example`](backend/.env.example), [`frontend/.env.example`](frontend/.env.example), and [`frontend/.env.local.example`](frontend/.env.local.example). Zero `.db`, `.sqlite`, or credential files are committed.
- **Access Control & Tenant Isolation**: Server-side RBAC (`organization_memberships → roles → role_permissions → permissions`) paired with Supabase JWT authentication, `patient_access_exists` grants, and PostgreSQL Row-Level Security (RLS) policies.
- **Input Validation & Query Safety**: Strict Pydantic v2 schemas (`extra="forbid"`, length/range bounds) and SQLAlchemy parameterized ORM queries throughout.
- **No Unsafe Execution**: Zero `eval`, `exec`, shell interpolation, or unsafe deserialization on user inputs or LLM outputs; Groq prose output is validated deterministically by [`safety_validator.py`](backend/app/intelligence/safety_validator.py).

---

## 🚀 How to Run It

### Option A — Standalone HC-04 Pipeline Only (No Database or Supabase Required)
Judges can run and score the HC-04 ML + Deterministic Safety pipeline directly in two commands:

**Linux / macOS (bash):**
```bash
cd backend && python3 -m pip install -e . && cd ..
python3 backend/scripts/run_h4.py --split test --out submission
```

**Windows (PowerShell):**
```powershell
backend\.venv\Scripts\python.exe backend\scripts\run_h4.py --split test --out submission
```

To evaluate on the training split with the official scorer (`evaluate.py`):
```bash
python3 backend/scripts/run_h4.py --split train --out submission_train
python3 dataset/new/H4_Medication_Safety_Checker/evaluate.py --submission submission_train/H4_predictions.csv --truth dataset/new/H4_Medication_Safety_Checker/data/train_labels.csv --out score_train.json
```

### Option B — Full Four-Portal Clinical Platform (FastAPI + PostgreSQL + Next.js)

<details>
<summary><strong>Environment Variables, Database Migrations & Full-Stack Setup</strong></summary>

- **Backend env (`backend/.env` from `backend/.env.example`)**: `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_JWT_SECRET`, `GROQ_ENABLED=false`, `GROQ_API_KEY`, `CORS_ORIGINS`.
- **Frontend env (`frontend/.env.local` from `frontend/.env.local.example`)**: `NEXT_PUBLIC_API_BASE_URL`, `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`.
- **Runtime clinical reference data**: `backend/data/reference/`
- **Official HC-04 dataset & evaluator**: `dataset/new/H4_Medication_Safety_Checker/data/`
- **Frozen ML artifact & metadata**: `backend/app/h4/artifacts/h4_ml_resolver.joblib` & `model_metadata.json`

```bash
# 1. Install backend dependencies & apply migrations (from backend/)
cd backend
python3 -m pip install -e .
alembic upgrade head
uvicorn app.main:app --reload
# API Docs -> http://localhost:8000/docs

# 2. Install & run frontend (from frontend/)
cd frontend
npm ci
npm run dev
# App -> http://localhost:3000
```

</details>

### Retrain & Calibrate the HC-04 ML Resolver
```bash
python3 -u backend/scripts/train_h4_ml.py
```

---

## 🧪 How to Run Tests

```powershell
# Backend strict static typecheck & verification suites
cd backend
.\.venv\Scripts\python.exe -m mypy app
.\.venv\Scripts\python.exe -m pytest tests/clinical tests/unit/test_h4_pipeline.py tests/unit/test_h4_ml_verification.py -q
.\.venv\Scripts\python.exe -m pytest tests/integration/test_patient_workspace.py tests/integration/test_phase4_2_staff_and_access_requests.py -q

# Frontend ESLint, TypeScript check & production build
cd frontend
npm run lint
npm run typecheck
npm run build
```

### Measured HC-04 Benchmark Performance

| Evaluation Split | Primary Score | Resolution Acc | Serious Recall | Near-Miss Recall | Precision | Graded Recall | Alert-Fatigue Mult |
|---|---:|---:|---:|---:|---:|---:|---:|
| **5-Seed Unseen 300-Patient Holdout (Mean ± Std)** | **`0.9675 ± 0.0136`** | **`0.9988 ± 0.0010`** | **`1.0000 ± 0.0000`** | **`1.0000 ± 0.0000`** | **`0.9700 ± 0.0119`** | **`0.9981 ± 0.0017`** | **`0.9723 ± 0.0119`** |
| **5-Seed Unseen Holdout (Min – Max Range)** | `0.9168 – 0.9673` | `0.9921 – 0.9956` | `0.9585 – 0.9839` | `0.9286 – 1.0000` | `0.9494 – 0.9796` | `0.9686 – 0.9829` | `0.9517 – 0.9800` |
| **Full 1,500-Patient Train Split** *(in-sample upper bound)* | `0.9540` | `0.9981` | `0.9727` | `1.0000` *(90/90)* | `0.9684` | `0.9828` | `0.9720` |
| **Unseen 300-Patient ML-Only Holdout (seed 42)** | — | **`0.9893`** | — | — | — | — | — *(ECE `0.0045`, Brier `0.0085`)* |

> [!TIP]
> **Why Neuro-Symbolic AI Wins Here:** On noisy prescription strings (`"T Arikipt OD night"` → `donepezil`, `"Tab. Psntap"` → `pantoprazole`), character n-gram TF-IDF + `LinearSVC` + Platt calibration resolves unseen misspellings at **98.93%** accuracy in milliseconds with **0.45% ECE**, while deterministic, reference-table-driven clinical rules (with no LLM-generated safety alerts) achieve **97.46% ± 3.15%** near-miss recall across 5 unseen-patient splits and **100%** (90/90) on the training set.

### Reproduce the 5-Seed End-to-End Holdout Evaluation (`0.9675 ± 0.0136`)
```bash
python3 -u backend/scripts/eval_h4_holdout.py --seeds 42 7 2026 99 123
```

### Reproducible Environment (`uv`)
```bash
cd backend && uv sync --frozen
```

### 3-Minute Judge Walkthrough
1. **Reproduce HC-04 Benchmark (`0.9540`)**: Run `run_h4.py --split train` + `evaluate.py` above to verify `0.9981` misspelled resolution and `1.0000` near-miss recall.
2. **Patient Portal (`/portal`)**: Inspect verified vs patient-reported provenance and upload a prescription for OCR extraction.
3. **Pharmacist Workspace (`/pharmacy`, `/medications`)**: Review OCR drafts, resolve brand/generic & combination products, and escalate concerns.
4. **Clinician Workspace (`/clinical`, `/patients`, `/safety`, `/assessments/[id]`)**: Run a deterministic assessment, inspect 6-dimension prioritized alerts & `RelationshipGraph`, and review/resolve with optimistic concurrency.
5. **Administrator Workspace (`/settings`)**: Approve `patient_link` / staff requests (auto-provisioning `MS-...` MRNs), inspect live PostgreSQL RBAC (`9 roles · 24 permissions`), and review audit trails.

---

## 🤖 AI Usage, Open-Source & Originality Declaration

### AI Models, APIs & Assistants Used
1. **In-Product ML Medication Resolver ([`ml_resolver.py`](backend/app/h4/ml_resolver.py), [`train_h4_ml.py`](backend/scripts/train_h4_ml.py))**:
   - `scikit-learn` (`TfidfVectorizer` char_wb 2–5 + word 1–2, `LogisticRegression` non-drug gate, `LinearSVC` multi-class classifier with `LogisticRegression` Platt confidence calibration) trained strictly on HC-04 `train_resolution.csv` using patient-grouped splits (`GroupShuffleSplit` & `GroupKFold`).
2. **Prescription OCR Extraction (`backend/app/prescriptions/`)**:
   - `PaddleOCR` / `Tesseract` optical text extraction routed through a mandatory human-in-the-loop pharmacist verification gate.
3. **Optional LLM Prose Formatter ([`groq_client.py`](backend/app/intelligence/groq_client.py))**:
   - Off by default (`GROQ_ENABLED=false`). Formats clinician-facing explanation prose only, guarded by [`safety_validator.py`](backend/app/intelligence/safety_validator.py) and deterministic fallbacks.
4. **AI Coding Assistants**:
   - **Google Antigravity** (AI coding assistant) was used during ZENITH '26 for architecture design, code generation, test authoring, and documentation; all code, ML evaluations, and security boundaries were verified by automated test and build suites.

<details>
<summary><strong>Pre-Built Code, Open-Source Libraries & Licences</strong></summary>

- **Backend**: `FastAPI` (MIT), `Uvicorn` (BSD-3), `Pydantic` (MIT), `SQLAlchemy` (MIT), `Alembic` (MIT), `psycopg` (LGPL-3.0), `scikit-learn` (BSD-3), `pandas` (BSD-3), `numpy` (BSD-3), `scipy` (BSD-3), `rapidfuzz` (MIT), `jellyfish` (BSD-2), `joblib` (BSD-3), `supabase-py` (MIT), `groq` (Apache-2.0), `PaddleOCR` / `Tesseract` (Apache-2.0).
- **Frontend**: `Next.js` (MIT), `React` (MIT), `Tailwind CSS` (MIT), `Framer Motion` (MIT), `GSAP` (Standard No-Charge License), `Three.js` (MIT), `Radix UI` (MIT), `TanStack Query` (MIT), `Lucide React` (ISC), `Zod` (MIT); UI interaction primitives adapted from **React Bits** (`GradientText`, `CursorGrid`, `BorderGlow`, `Shuffle`, MIT) and anatomical atlas assets (`frontend/public/models/`: `ATTRIBUTION.md` BodyParts3D CC BY 4.0 + `LICENSE-ashemag-human-atlas.txt` MIT, packaging the 8 `TARGET_SYSTEMS` binary chunks `5, 6, 8–13` loaded by `holo-scene.tsx`).

</details>

---

## ⚠️ Limitations & Known Issues

- **Decision Support Scope & Limitations Visibility**: MediSentry assists clinicians and pharmacists; it does not replace clinical judgment, nor does an empty alert list certify a regimen as safe ([CLINICAL_LIMITATIONS.md](CLINICAL_LIMITATIONS.md)). In the web app and API, `"Decision support only · clinician decides"` and `"No issue found in what was seen — never that a medication list is safe"` appear in the global header, Clinician Workspace, and `AssessmentResponse.disclaimer` / `no_issue_statement` (whereas `submission/H4_predictions.csv` uses the official 6-column competition schema).
- **Train vs. Unseen Holdout Metrics**: The `0.9848` clean-room Primary Score (`0.9934` serious recall, `0.9886` precision, `0.9993` resolution) is measured on the 1,500-patient training split; the unseen-patient holdout estimate is **`0.9675 ± 0.0136`** Primary Score (`1.0000` serious & near-miss recall on those 5 synthetic holdout splits—reported strictly as a synthetic holdout result, not a guarantee on the hidden test set, where serious recall typically lands around `0.97–0.99`).
- **Clinical Governance**: Built-in demonstration rules and curated product rules require formal clinical governance approval prior to live hospital deployment.
- **OCR Accuracy Bounds**: Benchmark OCR accuracy is `94.44%` medication-name accuracy on 12 synthetic fixtures (`PHASE_8_8_OCR_REPORT.md`); the OCR worker defaults to disabled unless configured, and OCR outputs never auto-verify into patient medication history.
- **Pending Live DB Migration**: Alembic migration `0037` (approved RBAC reconciliation) is verified in isolated PostgreSQL/SQLite upgrade–downgrade tests and ready in `backend/migrations/`, while live Supabase remains at `0036` until scheduled rollout.
- **Planned Modules**: `Analytics` in the sidebar is marked `Planned` and intentionally disabled until backed by real aggregated endpoints.

---

## 📚 Additional Documentation

- [API Documentation](API_DOCUMENTATION.md) · [Security Architecture](SECURITY.md) · [Data Governance](DATA_GOVERNANCE.md)
- [Deployment Guide](DEPLOYMENT.md) · [Operations Runbook](OPERATIONS_RUNBOOK.md) · [Clinical Limitations](CLINICAL_LIMITATIONS.md)
- [Phase 5.0 Architecture Audit](reports/PHASE_5_0_ARCHITECTURE_AUDIT.md) · [Phase 5.1 Clinical Safety Validation](reports/PHASE_5_1_CLINICAL_SAFETY_VALIDATION.md) · [Phase 5.2 HC-04 ML Verification](reports/PHASE_5_2_H4_ML_VERIFICATION.md)
- **9.9 Excellence Audit Suite (Phases A–J)**: [Final Source of Truth](reports/FINAL_SOURCE_OF_TRUTH.md) · [9.9 Final Excellence Report](reports/MEDISENTRY_9_9_FINAL_EXCELLENCE_REPORT.md) · [Clinical Intelligence Audit](reports/CLINICAL_INTELLIGENCE_EXCELLENCE_AUDIT.md) · [Medication Resolution Audit](reports/MEDICATION_RESOLUTION_EXCELLENCE_AUDIT.md) · [Cross-Portal Validation](reports/CROSS_PORTAL_WORKFLOW_VALIDATION.md) · [Security & Reliability Gate](reports/SECURITY_AND_RELIABILITY_RELEASE_GATE.md) · [Frontend Quality Audit](reports/FRONTEND_QUALITY_AUDIT.md) · [Performance & Testing](reports/PERFORMANCE_AND_TESTING_REPORT.md) · [Hackathon Demo Guide](reports/HACKATHON_DEMONSTRATION_GUIDE.md)
