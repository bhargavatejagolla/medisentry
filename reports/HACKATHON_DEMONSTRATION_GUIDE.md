# MediSentry — Reproducible Hackathon Demonstration Guide (Phase I)

**Purpose:** 3-minute, end-to-end synthetic-patient demonstration using persisted backend records and deterministic clinical safety rules (never real patient PHI).

---

## 1. Startup & Seeding (Reproducible Local Stack)
1. **Backend:** `cd backend && .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload`
2. **Seed Synthetic Hospital:** `cd backend && .\.venv\Scripts\python.exe scripts/seed_demo_hospital.py`
3. **Frontend:** `cd frontend && npm run dev` (open `http://localhost:3000`)

---

## 2. 3-Minute Synthetic Judge Walkthrough

1. **Patient Intake (`/portal`) — Unverified Context & Prescription Upload:**
   - Sign in as Patient, upload a synthetic prescription containing `"tab niroxen 500 sos"` (misspelled `naproxen`), `"Tab Disprin OD"` (`aspirin`), and `"Insulin pen needles"` (device consumable), alongside `"ASA sensitive asthma"` in allergies and `eGFR = 28`.
2. **Pharmacist Review (`/pharmacy`) — Confidence-Aware Identity & Reconciliation:**
   - Pharmacist inspects the persisted prescription job.
   - `"Insulin pen needles"` is cleanly excluded as `non_drug` (no false insulin alert).
   - `"tab niroxen 500 sos"` resolves to `naproxen` (`fuzzy 0.80`), flagged `< 0.88` for pharmacist confirmation rather than silently trusting unverified OCR.
   - Pharmacist confirms identity and escalates to the assigned Clinician.
3. **Clinician Assessment (`/clinical`) — Deterministic Safety & Audit Trail:**
   - Deterministic engine evaluates verified context + medications:
     - **Major DDI:** `aspirin;naproxen` (GI bleed / antiplatelet antagonism).
     - **Contraindication:** `naproxen` in `nsaid_hypersensitivity` / `asthma`.
   - Clinician reviews the exact rule, severity, supporting patient context, and suggested action, records a decision (`confirm` / `defer`) with rationale, and verifies the persisted **Audit Log** in Administrator (`/settings`).
4. **CLI Reproducibility Check (1 Command):**
   - `backend\.venv\Scripts\python.exe backend\scripts\eval_h4_holdout.py` -> reproduces `0.9675 ± 0.0136` primary score across 5 unseen patient-grouped splits.
