# MediSentry — 12-Phase Product & Engineering Roadmap

**Product:** Clinical Medication Safety Intelligence Platform  
**Team:** Quantum Quotients · ZENITH '26 · HC-04  
**Rule:** Never advance to the next phase until the current phase works, is tested, connected, and documented.

---

## The Medication Safety Intelligence Loop
1. **Collect** — Patient details, medication history, prescriptions, and clinical context.
2. **Reconcile** — Resolve brand names, generics, spelling errors, strengths, duplicates, and uncertainty.
3. **Analyze** — Run evidence-backed deterministic safety rules and risk assessments.
4. **Explain** — Show severity, evidence, confidence, limitations, and suggested review actions.
5. **Review** — Clinician acknowledges, escalates, or dismisses findings with a reason.
6. **Monitor** — Compare assessments and identify new, resolved, and persistent risks.

---

## Phases 0–11

| Phase | Name | Deliverable & Definition of Done |
|---|---|---|
| **0** | **Architecture & Foundation** | Clean repo, verified engine boundaries (zero FastAPI/DB/LLM imports in `engine/`), baseline tests (`pytest` + `mypy`), Supabase/local DB config, `ROADMAP.md` & `ARCHITECTURE.md` |
| **1** | **Complete Product Design System** | Enterprise clinical sidebar & app shell, global search / command palette, responsive dark/light theme, reusable design tokens (`shadcn/ui`), loading/error/empty/success states |
| **2** | **Supabase & Database Architecture** | Full PostgreSQL schema, Supabase Auth JWT verification, role-based access (`clinician`, `pharmacist`, `patient`, `admin`), patient-level authorization, RLS policies, Alembic migrations, Storage policies, audit logging |
| **3** | **Patient Intelligence** | Full patient registration & clinical profile CRUD, diagnoses & history, medication CRUD (`active` / `discontinued` / `historical` / `unknown`), source & date tracking, reconciliation workflow |
| **4** | **Medication Intelligence** | Open-source & India-aware drug catalogue (RxNorm / DailyMed / openFDA / PubChem + Indian brands), normalization, alias & typo resolution, confidence & ambiguity handling, versioned ingestion |
| **5** | **Safety Intelligence Engine** | Interactions, duplicate therapies, renal adjustment rules, contraindications, context-aware prioritization, traceable `rule_id` & `reference_version` |
| **6** | **Explainability & Clinician Workflow** | Detailed alert investigation drawer, rule provenance, match confidence, suggested review action, acknowledge/escalate/dismiss with reason, audit trail |
| **7** | **Continuous Monitoring** | Medication timeline, assessment comparison, Risk Diff (new, resolved, persistent alerts), historical reassessment |
| **8** | **AI & Prescription Intelligence** | Prescription upload (Supabase Storage), PaddleOCR extraction, structured Pydantic extraction (bounded LLM/Groq), brand/generic resolution, mandatory human confirmation |
| **9** | **Advanced Intelligence** | Polypharmacy deprescribing reasoning chain, medication burden analysis, risk trends, clinician feedback loop, optional `scikit-learn` prioritization benchmarked against baseline |
| **10** | **Production Readiness** | End-to-end Playwright tests, security & RLS review, performance testing, structured logging, Docker + Vercel + FastAPI + Supabase deployment, operational runbooks |
| **11** | **Hackathon Excellence (HC-04)** | Official `evaluate.py` & reference data integration, 300 near-miss recall verification, alert-fatigue optimization, matching benchmarks, rehearsed live demo & architecture pitch |
