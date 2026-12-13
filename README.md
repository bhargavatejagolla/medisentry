# MediSentry — HC-04

Medication safety engine for ZENITH '26 · Quantum Quotients.

## Quick start

```bash
# Run evaluation scoreboard (from repo root)
backend\.venv\Scripts\python.exe -m evaluation.runner

# Run tests (from backend/)
cd backend
.venv\Scripts\python.exe -m pytest -q

# Run API server (from backend/)
cd backend
.venv\Scripts\python.exe -m uvicorn app.main:app --reload
# -> http://localhost:8000/docs
```

## What works right now

- Medication resolver (exact generic, exact brand, fuzzy, phonetic, strength-stripping normalizer)
- Deterministic safety engine (interactions, renal, contraindications, duplicates & conflicting strengths)
- Alert prioritizer (de-dupe, budget, hard rule: serious alerts never hidden)
- Deterministic explainer (pure Python default; Groq optional via `GROQ_ENABLED=true`)
- End-to-end assessment pipeline & FastAPI preview endpoint
- Evaluation harness with scoreboard (`evaluation/metrics.json`)
- Clinical safety test matrix + resolver unit tests

## Adapter seam

When the real HC-04 reference files arrive:
- Update `backend/app/domain/reference.py` loaders to match their columns
- Drop the files into `backend/data/reference/`
- Nothing in `backend/app/engine/` changes

## Groq boundary

Groq lives ONLY in `backend/app/intelligence/groq_client.py` for optional explainer prose formatting (off by default).
Set `GROQ_ENABLED=true` and `GROQ_API_KEY=...` to enable. If Groq fails or drops facts, the deterministic template is used.

## Phase 3 — Patient Intelligence

Phase 3 audit and domain architecture documents:

- [Phase 3.0 — Existing System Audit & Gap Analysis](docs/phase-3/PHASE-3.0-EXISTING-SYSTEM-AUDIT.md)
- [Phase 3.1 — Patient Domain Architecture & Workflow Design](docs/phase-3/PHASE-3.1-PATIENT-DOMAIN-ARCHITECTURE.md)

## Current implementation

- Phase 3.2–3.3: Patient registration, organization-scoped identity, patient registry, profile aggregate and clinical workspace integration. See `docs/phase-3/PHASE-3.2-3.3-PATIENT-REGISTRY-AND-WORKSPACE.md`.

### Phase 3.4–3.5 — Clinical Context & History

See [`docs/phase-3/PHASE-3.4-3.5-CLINICAL-CONTEXT-AND-HISTORY.md`](docs/phase-3/PHASE-3.4-3.5-CLINICAL-CONTEXT-AND-HISTORY.md) for structured diagnoses, allergies, observations, pregnancy knowledge state, encounter management, clinical timeline APIs, migration 0007 and verification notes.

### Phase 3.6–3.7 — Medication management and provenance

See `docs/phase-3/PHASE-3.6-3.7-MEDICATION-MANAGEMENT-AND-PROVENANCE.md` for the patient-scoped medication CRUD API, lifecycle states, provenance/change history, frontend integration, migration 0008 and verification notes.

## Phase 3 completion documentation

- [Phase 3.10–3.12 Patient Workspace, Security & Acceptance](docs/phase-3/PHASE-3.10-3.12-PATIENT-WORKSPACE-ACCEPTANCE.md)

## Phase 4 — Medication Intelligence

- [Phase 4.0–4.1 Medication Intelligence Audit & Canonical Catalogue Architecture](docs/phase-4/PHASE-4.0-4.1-MEDICATION-INTELLIGENCE-ARCHITECTURE.md)
- Migration `0010_medication_catalogue` adds version provenance, typed medication concepts, ingredient composition, manufacturers, product metadata and versioned external identifiers.

## Phase 5 — Clinical Intelligence & Safety Platform

- [Phase 5 Audit](docs/phase-5/PHASE_5_AUDIT.md) and [Phase 5-A Foundation Audit](docs/phase-5/PHASE_5A_FOUNDATION_AUDIT.md)
- Migrations `0016_clinical_evidence_ddi` and `0017_review_history_and_rls` add governed clinical sources, evidence registry, versioned rules, DDI rules, alert optimistic-concurrency versioning, structured append-only review history, and PostgreSQL RLS policies.
- Unified deterministic orchestrator (`backend/app/clinical/engine/orchestrator.py`) executes context (`context.py`), ingredient-aware DDI (`interactions.py`), duplicate therapy & daily dose ceilings (`duplicates.py`), renal/dose safety (`renal.py`), patient-context contraindications (`contraindications.py`), polypharmacy & monitoring (`polypharmacy.py`), and 6-dimension prioritization (`prioritizer.py`).
- Clinician UI includes `/safety` (Interaction, Duplicate & Renal Safety Workspace + Governed Evidence Explorer) and `/assessments/[id]` (immutable context & polypharmacy snapshots, interactive `RelationshipGraph`, assessment comparison, and structured alert review timeline).
- **Important limitation:** Built-in demonstration rules and curated product-layer rules require formal clinical governance/approval before production clinical deployment; passing automated tests does not constitute independent clinical validation.

## Official HC-04 Pipeline & Submission Reproduction

The isolated competition pipeline lives in `backend/app/h4/` and reads the official reference tables from `dataset/new/H4_Medication_Safety_Checker/data/` without using any training labels at inference time.

```powershell
# 1. Run on training split & score with the official evaluator
backend\.venv\Scripts\python.exe backend\scripts\run_h4.py --split train --out submission_train
backend\.venv\Scripts\python.exe dataset\new\H4_Medication_Safety_Checker\evaluate.py --submission submission_train\H4_predictions.csv --truth dataset\new\H4_Medication_Safety_Checker\data\train_labels.csv --out score.json

# 2. Generate official test submission (writes submission/H4_predictions.csv & submission/H4_resolution.csv)
backend\.venv\Scripts\python.exe backend\scripts\run_h4.py --split test --out submission

# 3. Run strict typecheck & test suite
cd backend
.venv\Scripts\python.exe -m mypy app
.venv\Scripts\python.exe -m pytest -q
```

**Clinical Safety Notice:** MediSentry is a clinician-assisting decision support tool ("clinician decides"). An empty alert list means no issue was found in what was seen—never that a medication list is safe, as lists may be incomplete.
