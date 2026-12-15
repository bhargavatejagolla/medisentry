# MediSentry — Product Blueprint

## 1. Core Product Identity
MediSentry is a multi-organization, clinician-assisted **Medication Safety & Identity Intelligence Platform** built around the **HC-04 (The Medication Safety Second Pair of Eyes)** hospital scenario:
- Patients accumulate prescriptions from multiple prescribers (primary physician, specialist, OPD/clinic) across handwritten slips, strips, and bottles.
- No single prescriber sees the full list; brand names, generics, abbreviations, misspellings, and combination products obscure dangerous interactions, duplicate therapies, renal-unsafe doses, and contraindications.
- **Safety boundary**: Deterministic clinical rules + human clinician/pharmacist verification remain authoritative. OCR, normalization, and ML ranking are decision support only and never silently confirm a medication or declare a list "safe".

## 2. Platform Architecture
- **Authentication**: Single Supabase Auth identity layer (`auth.users`) with `/login` and presentation-only role entry points (`/login/clinician`, `/login/pharmacist`, `/login/organization`, `/login/governance`, `/login/auditor`).
- **Tenant & Access Boundary**: PostgreSQL `organizations`, `organization_memberships`, `roles`, `permissions`, `patient_access`, and PostgreSQL Row-Level Security (`FORCE ROW LEVEL SECURITY`).
- **Frontend (`frontend/`)**: Next.js 16.5.1 + React 19 + TanStack Query + Zod-validated `apiRequest()` (`X-Organization-ID` + Supabase Bearer JWT).
- **Backend (`backend/`)**: FastAPI + SQLAlchemy 2 + Alembic (`0027_phase9_rls_active`) + PaddleOCR/extraction + Phase 4 Medication Resolver + Phase 5 Deterministic Safety Engine + Phase 9 Evidence/Feedback/Model Governance.
- **Isolated Competition Engine**: `backend/app/h4/` remains strictly isolated for `evaluate.py` and `submission/` generation.

## 3. Target Role-Oriented Workspaces
1. **Hospital Administrator (`/settings`)**: Organization profile, staff onboarding (`POST /roles/members`), role assignment/revocation, membership suspension/reactivation, operational audit visibility.
2. **Clinician / Physician (`/`, `/patients`, `/patients/[id]`, `/assessments/[id]`)**: Authorized patient registry, Patient 360° (conditions, allergies, eGFR/weight/pregnancy, consolidated medication history, prescriptions, reconciliation, safety assessments, longitudinal timeline), clinical decision & rationale.
3. **Pharmacist / Medication Reviewer (`/workqueue`, `/medications`, `/patients/[id]/prescriptions/[jobId]/review`, `/alerts/[id]`)**: Assigned review queue, side-by-side prescription OCR verification, candidate comparison, duplicate/strength/form conflict resolution, escalation to clinician.
4. **Medical Records / Intake Staff (`/patients`, `/patients/[id]`)**: Patient registration, prescription document upload, source prescriber/date metadata entry, OCR job tracking and re-upload handling.
5. **Auditor / Clinical Governance Reviewer (`/intelligence`, `/safety`, `/monitoring`)**: Read-only audit trail inspection, clinical evidence approval/supersession, feedback dataset governance, signed ML model approval/deployment/rollback.

## 4. UI/UX Design Direction
- **Task-oriented role workspaces**: Every screen answers *who is using it*, *what needs action*, *what provenance/evidence supports it*, and *what happens next*.
- **Clinical Glassmorphism & Hierarchy**: Restrained dark/light surfaces with subtle translucent glass panels (`--glass-border`, backdrop blur where appropriate), deep-teal primary clinical accent, clear severity tiers (`contraindicated` > `major` > `moderate` > `minor`), and explicit uncertainty/limitations badges.
- **Zero Fake Data Policy**: Every count, alert, patient, catalogue match, evidence passage, and model status must come from PostgreSQL or an honest unavailable/empty state.
