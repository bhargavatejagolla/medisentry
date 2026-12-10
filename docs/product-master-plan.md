# MediSentry — Locked Product & Engineering Master Plan

**Team:** Quantum Quotients · ZENITH '26 · HC-04  
**Status:** LOCKED FOR PLANNING (No code execution until phase sign-off)

---

## 1. Product Vision
**MediSentry** is an AI-powered Medication Safety & Clinical Decision Support Platform — a *"second pair of eyes for every medication decision"* designed for real hospitals, clinicians, pharmacists, and patients, while winning **HC-04** on every evaluation metric.

### Core Workflow (End-to-End Connected Modules)
1. **Patient Registration & Clinical Profile**: Identity, age, weight, diagnoses, eGFR, pregnancy status, and clinical context.
2. **Medication Collection**: Manual entry, structured import, or prescription image/PDF upload (OCR + human confirmation).
3. **Medication Identity Resolution**: Exact generic, exact brand, normalization, RapidFuzz + phonetic matching, candidate ranking, confidence score, and ambiguity confirmation.
4. **Medication Reconciliation**: Distinguish `active`, `discontinued`, `historical`, `unknown` status, duplicate entries, conflicting strengths/instructions, and patient-reported vs. clinician-verified meds (preserving original names).
5. **Clinical Safety Intelligence Engine**:
   - Drug–drug interactions (authoritative reference pairs)
   - Duplicate therapy (same ingredient + same therapeutic class)
   - Renal safety (eGFR thresholds + `renal_adjustment_flag` review)
   - Contraindications (pregnancy + diagnosis restrictions)
   - Polypharmacy review & deprescribing consideration reasoning chain
6. **Risk Prioritization & Alert-Fatigue Shield**: Rank by severity, confidence, and clinical context; never hide serious alerts; suppress/group low-severity noise.
7. **Explainable Clinical Recommendations**: Show *what was detected*, *why it matters*, *suggested clinician action*, *rule/reference ID*, *match confidence*, *limitations*, and *"clinician decides"* disclaimer.
8. **Clinician Review & Audit**: Acknowledge, escalate, or dismiss (with mandatory reason), persisted with full audit trail.
9. **Continuous Medication Monitoring (Risk Diff)**: Re-run checks whenever medications or clinical context change; show new alerts, resolved alerts, and unchanged counts.

---

## 2. Role-Based Experiences
| Role | Primary Workspace |
|---|---|
| **Clinician** | Clinical Command Center (open alerts, high-priority queue, unresolved matches), Patient Workspace, Safety Report, Alert Review, Risk Diff |
| **Pharmacist** | Medication Reconciliation Queue, Ambiguous Brand/Generic Resolution, Duplicate Class Review |
| **Patient** | Dynamic Patient Portal: view current/historical meds, upload prescriptions (human-confirmed), report corrections, **MediSentry Safety Passport** (authenticated, time-limited QR/PDF summary) |
| **Administrator** | User/role management, reference dataset versioning, audit logs |

*(Hackathon priority: Clinician + Dynamic Patient Input/Portal first, then Pharmacist & Admin extensions.)*

---

## 3. Open-Source Medicine Data + HC-04 Adapter
- Use open-source medicine datasets (e.g., **OpenFDA / RxNorm / Indian brand-generic & NLEM mappings**) to populate a rich, realistic reference database (`~500+` medicines, `~2,000+` interactions, renal rules, contraindications) so the product works dynamically right now.
- Keep `backend/app/domain/reference.py` as the strict **Adapter Seam** so official HC-04 CSV/JSON files and `evaluate.py` drop in cleanly on hackathon day without changing `engine/`.

---

## 4. Responsible AI / ML & Groq Boundaries
- **Deterministic Rules = Source of Truth**: Generative AI **never** invents drug interactions, contraindications, or dosage recommendations.
- **Groq API (`llama-3.3-70b-versatile`)** is bounded strictly to `backend/app/intelligence/`:
  1. **Prescription OCR Post-Processing**: Extract medicine names, strengths, and instructions from OCR text → always shown for **human confirmation** before saving.
  2. **Explainability Formatting**: Reformat structured deterministic alert facts into clear clinician/patient prose → validated so every clinical fact & drug name survives, with automatic fallback to deterministic templates.
- **ML Prioritization Research (`scikit-learn`)**: Experimental alert-ranking/prioritization model benchmarked against the deterministic baseline; promoted only if it measurably improves `evaluate.py` score without hurting serious-issue recall.

---

## 5. Production Stack & Database Design
- **Frontend**: Next.js 15 (App Router) + TypeScript + Tailwind CSS + shadcn/ui + Framer Motion + Recharts + TanStack Query + Zod.
- **Backend**: Python 3.12 + FastAPI + Pydantic v2 + RapidFuzz + Jellyfish + Pandas/NumPy + Scikit-learn + OCR (Tesseract/PaddleOCR) + Groq SDK.
- **Database & Auth**: **Supabase** (PostgreSQL + Auth JWT + Storage for prescriptions + Row Level Security).
- **Schema Tables**:
  - `users`, `patients`, `medications`, `medication_aliases`, `patient_medications`
  - `interaction_rules`, `renal_rules`, `contraindication_rules` (all versioned)
  - `safety_assessments`, `safety_alerts`, `clinical_reviews`, `audit_logs`, `prescription_documents`
- **Deployment & CI**: Docker, GitHub Actions, Vercel (Frontend), Containerized FastAPI (Backend).

---

## 6. Non-Negotiable Safety & Engineering Standards
1. Every alert is traceable to a `rule_id` and `reference_version`.
2. Every medication match carries a confidence score and uncertainty/ambiguity flag; serious alerts with uncertain matches are **never** hidden.
3. Incomplete medication lists are explicitly disclosed; no-issue assessments **never** claim a list is *"safe"*.
4. Patient data, prescriptions, and reviews are protected by Supabase Auth + backend authorization + RLS + audit logs; never expose the service-role key to the browser.
5. `evaluation/runner.py` (and `evaluate.py` when provided) is the quantitative gate: serious recall, 300 seeded near-misses, fuzzy match accuracy, and low-severity alert volume.

---

## 7. Locked Upgrade Roadmap (Agreed Decisions)
- **Data**: Expand `backend/data/reference/` with open-source medicine & interaction datasets (~500+ drugs, ~2,000+ interactions, Indian brand aliases, renal & pregnancy rules) while keeping `domain/reference.py` as the hot-swappable HC-04 adapter.
- **Infra & Auth**: Wire **Supabase** (PostgreSQL + Auth JWT + Storage + RLS + `audit_logs`) with local SQLite fallback for offline CI/tests.
- **Execution Stages**:
  - **Stage A — Open-Source Reference + Benchmark**: Expand reference data + 300 seeded near-miss & misspelling benchmark; tune RapidFuzz + phonetic resolver & alert-fatigue thresholds.
  - **Stage B — Supabase Schema, Auth, & Audit**: Full 13-table schema, Supabase JWT verification + RLS, role-based access (`clinician`, `pharmacist`, `patient`, `admin`), and audit logging.
  - **Stage C — Intelligence Layer (Groq + ML)**: Bounded Groq explainer formatting (fact-validated) + Prescription OCR upload/extraction (human-confirmed) + scikit-learn prioritization benchmarked against deterministic baseline.
  - **Stage D — Dynamic Multi-Role Frontend**: Full Next.js 15 + shadcn/ui + Framer Motion + Recharts experience — Dynamic Patient Intake & Portal, Clinician Command Center, Pharmacist Reconciliation Queue, Admin Reference/Audit Console, Medication Timeline, Risk Diff, and **MediSentry Safety Passport** (authenticated QR/PDF).
  - **Stage E — HC-04 Official Drop-In & Phase 7 Deploy**: Swap official HC-04 files + `evaluate.py` on Dec 18, verify gate, deploy Vercel + containerized FastAPI + Supabase.

