<div align="center">

![MediSentry — The Medication Safety Second Pair of Eyes](docs/assets/medisentry-banner.svg)

[![Backend](https://img.shields.io/badge/Backend-FastAPI_%7C_Python_3.12-0D2632?style=for-the-badge&logo=fastapi&logoColor=22C7C0)](backend/)
[![Frontend](https://img.shields.io/badge/Frontend-Next.js_16_%7C_React_19-0D2632?style=for-the-badge&logo=nextdotjs&logoColor=69D9F0)](frontend/)
[![Database](https://img.shields.io/badge/Database-PostgreSQL_%2B_RLS-0D2632?style=for-the-badge&logo=postgresql&logoColor=22C7C0)](backend/alembic/)
[![Typecheck](https://img.shields.io/badge/Mypy-Strict_188_Files-0D2632?style=for-the-badge&logo=python&logoColor=A99BFF)](backend/pyproject.toml)

**Bringing fragmented multi-doctor prescriptions together, resolving medication identities, detecting clinical safety risks deterministically, and keeping clinicians in control.**

[System Architecture](#-system-architecture) · [Four-Portal Ecosystem](#-four-portal-role-based-ecosystem) · [Clinical Safety Pipeline](#-clinical-safety--provenance-flow) · [Quick Start](#-quick-start) · [HC-04 Benchmark](#-official-hc-04-pipeline)

</div>

---

> [!IMPORTANT]
> **Clinical Safeguard ("Clinician Decides"):** MediSentry is a deterministic clinical decision-support platform, not an autonomous prescriber. An empty alert list means no issue was detected in the recorded data—never that a patient's medication list is safe, as external or unrecorded prescriptions may still be missing.

---

## 🎯 The HC-04 Problem & MediSentry Solution

At **Chandrapuri District Hospital**, patients frequently take medications prescribed across **multiple doctors over years** (primary physician, specialists, and private/OPD clinics) recorded on handwritten slips, strips, and bottles mixing brand names (e.g., *Glycomet-GP 1*), generic names, abbreviations, and misspellings.

MediSentry solves this end-to-end across four connected clinical portals:

| Challenge | MediSentry Capability |
|---|---|
| **Fragmented Medication Lists** | Consolidates patient-reported, OCR-extracted, and clinician-prescribed medications with explicit provenance (`verified` vs `unconfirmed`) and lifecycle states (`active`, `discontinued`, `historical`). |
| **Brand / Generic / Combo Ambiguity** | Multi-tier resolver (exact generic, exact brand, `rapidfuzz` fuzzy match, `jellyfish` metaphone phonetic match) + canonical ingredient expansion so combination drugs never self-interact. |
| **Missed Clinical Hazards** | Deterministic dual-evaluator safety engine checking **drug–drug interactions**, **duplicate therapy & conflicting strengths**, **renal eGFR thresholds & daily ceilings**, **pregnancy / allergy / age / condition contraindications**, and **polypharmacy (8+ active meds)**. |
| **Alert Fatigue** | 6-dimension prioritization (`priority_tier`, `urgency`, `patient_applicability`, `context_completeness`, `evidence_quality`, `policy_rationale`) + deduplication + optimistic-concurrency review & clinician escalation workflows. |

---

## 🏗 System Architecture

```mermaid
flowchart TB
    subgraph Client["Frontend — Next.js 16 + React 19 + Tailwind v4"]
        UI_P["Patient Portal (/portal)"]
        UI_PH["Pharmacist Workspace (/pharmacy, /medications)"]
        UI_C["Clinician Workspace (/clinical, /patients, /safety, /assessments)"]
        UI_A["Administrator Settings (/settings)"]
        VIZ["3D & Interactive UI (Three.js, GSAP, Framer Motion, RelationshipGraph)"]
    end

    subgraph Security["Auth, RBAC & Multi-Tenant Isolation"]
        SUPA["Supabase Auth (JWT)"]
        RBAC["PostgreSQL RBAC (9 Roles · 24 Permissions)"]
        RLS["PostgreSQL Row-Level Security (Organization + PatientAccess)"]
    end

    subgraph API["FastAPI Backend (backend/app/api)"]
        R_PAT["patients.py · portal.py · clinical.py"]
        R_RX["prescriptions.py · documents.py · reconciliation.py · pharmacy.py"]
        R_SAFE["assessments.py · alerts.py · clinical_intelligence.py · monitoring.py"]
        R_ORG["roles.py · organization.py · audit.py · workqueue.py"]
    end

    subgraph Core["Deterministic Clinical & Identity Core"]
        RES["Identity Resolver (engine/resolver.py + medications/resolver.py)"]
        ENG["Pure-Python Engine (engine/pipeline.py)"]
        ORCH["Clinical Orchestrator (clinical/engine/orchestrator.py)"]
        CTX["Context & Provenance Builder (clinical/context.py)"]
        EVD["Governed Evidence Registry (clinical/evidence.py)"]
        LLM["Optional Groq Prose Formatter (intelligence/groq_client.py + safety_validator.py)"]
    end

    subgraph Worker["Async Workers & Storage"]
        OCR["Prescription OCR Pipeline (PaddleOCR / Tesseract)"]
        DB[("PostgreSQL (SQLAlchemy 2.0 + Alembic)")]
        H4["Isolated HC-04 Batch Pipeline (app/h4/)"]
    end

    Client --> SUPA
    Client --> API
    API --> RBAC --> RLS --> DB
    R_RX --> OCR --> DB
    R_SAFE --> ENG
    R_SAFE --> ORCH
    ENG --> RES
    ORCH --> CTX
    ORCH --> EVD
    ENG -. "Optional prose only (cannot alter severity)" .-> LLM
    ENG --> DB
    ORCH --> DB
```

---

## 👥 Four-Portal Role-Based Ecosystem

MediSentry enforces least-privilege access across PostgreSQL `roles → role_permissions → permissions` and `PatientAccessRow` / `PatientUserLinkRow`:

| Portal | Routes | Primary Responsibilities |
|---|---|---|
| **Patient Portal** | `/portal` | View personal health profile, verified vs patient-reported medications, upload prescriptions for OCR, track processing status, inspect safety notices, submit correction requests. |
| **Pharmacist Workspace** | `/pharmacy`, `/medications`, `/pharmacy/patients/[id]/prescriptions/[jobId]/review` | Review OCR extraction drafts, resolve brand/generic & combination products against canonical catalogue, run medication reconciliation, escalate safety concerns to clinicians. |
| **Clinician Workspace** | `/clinical`, `/patients`, `/patients/[id]`, `/safety`, `/assessments/[id]`, `/alerts/[id]`, `/workqueue`, `/monitoring` | Manage authorized patient registry (`MS-...` MRN), run deterministic safety assessments, inspect 6-dimension prioritized alerts & `RelationshipGraph`, compare longitudinal assessments, respond to pharmacist escalations. |
| **Administrator Workspace** | `/settings` | Organization overview, staff onboarding & role management, approve/reject `patient_link` and staff access requests (with automatic `MS-...` identifier & `care_lead` access provisioning), live PostgreSQL Permission Inspector, and audit logs. |

---

## 🔬 Clinical Safety & Provenance Flow

```mermaid
sequenceDiagram
    autonumber
    actor P as Patient / Intake
    participant OCR as OCR & Extraction
    actor PH as Pharmacist
    participant ENG as Deterministic Safety Core
    actor CL as Clinician

    P->>OCR: Upload prescription image/PDF
    OCR-->>PH: Extracted draft + confidence scores (never auto-verified)
    PH->>ENG: Confirm identity & complete reconciliation
    Note over PH,ENG: Only verified records enter authoritative medication history
    CL->>ENG: POST /assessments/patients/{id}
    ENG->>ENG: 1. Build ClinicalPatientContext (eGFR, pregnancy, allergies, stale >90d flags)
    ENG->>ENG: 2. Run engine/pipeline.py + clinical/engine/orchestrator.py
    ENG->>ENG: 3. Deduplicate (issue_type, rule_id, meds) & 6-dim prioritize
    ENG-->>CL: Persisted AssessmentSnapshot + Alerts + Evidence + Optional LLM Prose
    CL->>ENG: Review / Resolve / Escalate with optimistic concurrency (version check)
```

### AI / LLM Safety Boundary
- Groq integration lives **exclusively** in [`backend/app/intelligence/groq_client.py`](backend/app/intelligence/groq_client.py) (`GROQ_ENABLED=false` by default) and acts strictly as an optional `prose_formatter`.
- [`backend/app/intelligence/safety_validator.py`](backend/app/intelligence/safety_validator.py) and [`backend/app/intelligence/fallbacks.py`](backend/app/intelligence/fallbacks.py) guarantee that LLM output **never** alters severities, rule IDs, or clinical findings, falling back to deterministic templates if any fact is dropped or unavailable.

---

## 📁 Repository Structure

```text
medisentry/
├── backend/
│   ├── alembic/                  # PostgreSQL schema & RLS migrations
│   ├── app/
│   │   ├── api/                  # FastAPI routers (patients, assessments, alerts, pharmacy, roles, portal, ...)
│   │   ├── auth/                 # Supabase JWT verification & dependency injection
│   │   ├── authorization/        # RBAC catalogue, role service, RLS context binding, patient access
│   │   ├── clinical/             # DB-backed context, ingredient DDI, duplicates, renal, contraindications, polypharmacy, orchestrator
│   │   ├── db/                   # SQLAlchemy 2.0 models & session management
│   │   ├── domain/               # Core domain schemas, enums & ReferenceData loaders
│   │   ├── engine/               # Pure-Python deterministic resolver, reconciler, safety, prioritizer, explainer
│   │   ├── h4/                   # Isolated HC-04 batch CSV benchmark pipeline
│   │   ├── intelligence/         # Optional Groq prose formatter, evidence pack, safety validator
│   │   ├── medications/          # Canonical medication catalogue & identity resolver
│   │   ├── prescriptions/        # OCR preprocessing, PaddleOCR/Tesseract extraction & review workflow
│   │   └── services/             # Assessment orchestration, monitoring, dashboard & operational services
│   ├── data/reference/           # Reference dataset tables
│   ├── scripts/                  # CLI runners (run_h4.py, seeders, preflight checks)
│   └── tests/                    # Unit, clinical matrix, migration, integration & Postgres RLS suites
├── frontend/
│   ├── app/                      # Next.js App Router pages (/portal, /pharmacy, /clinical, /patients, /safety, /settings, ...)
│   ├── components/               # Glassmorphism UI, RelationshipGraph, 3D visuals, review workspaces
│   └── lib/                      # Typed API client, React Query keys & auth helpers
├── docs/                         # Architecture specs, assets & phase documentation
├── evaluation/                   # Evaluation harness & scoreboard
└── reports/                      # Engineering, RBAC, integration & clinical validation reports
```

---

## 🚀 Quick Start

### 1. Backend Setup & API Server
```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
# API Docs -> http://localhost:8000/docs
```

### 2. Frontend Setup & Dev Server
```powershell
cd frontend
npm install
npm run dev
# App -> http://localhost:3000
```

### 3. Verification & Quality Gates
```powershell
# Backend strict typecheck & tests
cd backend
.\.venv\Scripts\python.exe -m mypy app
.\.venv\Scripts\python.exe -m pytest tests/clinical -q

# Frontend typecheck & production build
cd frontend
npm run typecheck
npm run build
```

---

## 🏆 Official HC-04 Pipeline

The isolated competition pipeline in [`backend/app/h4/`](backend/app/h4/) reads official reference tables without using training labels at inference time:

```powershell
# Run on training split & evaluate
backend\.venv\Scripts\python.exe backend\scripts\run_h4.py --split train --out submission_train
backend\.venv\Scripts\python.exe dataset\new\H4_Medication_Safety_Checker\evaluate.py --submission submission_train\H4_predictions.csv --truth dataset\new\H4_Medication_Safety_Checker\data\train_labels.csv --out score.json

# Generate test submission (submission/H4_predictions.csv & submission/H4_resolution.csv)
backend\.venv\Scripts\python.exe backend\scripts\run_h4.py --split test --out submission
```

---

## 📚 Additional Documentation

- [API Documentation](API_DOCUMENTATION.md)
- [Security Architecture](SECURITY.md)
- [Clinical Limitations](CLINICAL_LIMITATIONS.md)
- [Data Governance](DATA_GOVERNANCE.md)
- [Deployment Guide](DEPLOYMENT.md)
- [Operations Runbook](OPERATIONS_RUNBOOK.md)
- [Phase 5.0 Architecture Audit](reports/PHASE_5_0_ARCHITECTURE_AUDIT.md) · [Phase 5.1 Clinical Safety Validation](reports/PHASE_5_1_CLINICAL_SAFETY_VALIDATION.md)
