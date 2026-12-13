# MediSentry Phase 5-A — Foundation Audit & Hardening Plan (`438bdc4`)

## 1. Existing System Map (Verified in `438bdc4`)

| Layer | Existing Files | Status |
|---|---|---|
| **Clinical Context (5.4)** | `backend/app/clinical/context.py` | Active; separates `unknown` / `no_known_allergies` / `known_allergies`, `pregnant` / `not_pregnant` / `unknown`, active vs inactive diagnoses, 90-day staleness, and contradictions. |
| **Evidence Governance (5.1)** | `backend/app/clinical/evidence.py`, `backend/app/api/clinical_intelligence.py` | Active; `auto_approve=False` demo seeding, source + locator + `applicable_concepts` provenance checks on approval, RBAC-protected `/clinical/sources` & `/clinical/evidence`. |
| **DDI Engine (5.2)** | `backend/app/clinical/interactions.py` | Active; combination-product ingredient expansion, no self-interaction, approved-source + approved-evidence gate. |
| **Duplicate Therapy (5.3)** | `backend/app/clinical/duplicates.py` | Active; ingredient, strength-variant, combo-overlap, therapeutic-class, intentional combination, and daily dose ceiling checks. |
| **Renal & Dose (5.5)** | `backend/app/clinical/renal.py` | Active; eGFR contraindications/adjustments, renal daily dose ceiling, missing/stale eGFR propagation. |
| **Contraindications (5.6)** | `backend/app/clinical/contraindications.py` | Active; allergy, cross-reactivity, pregnancy, pediatric/geriatric age, weight-adjusted dose, active-condition checks. |
| **Polypharmacy (5.7)** | `backend/app/clinical/polypharmacy.py` | Active; descriptive burden & shared monitoring requirements. |
| **Orchestrator & Prioritizer (5.8–5.9)** | `backend/app/clinical/engine/orchestrator.py`, `prioritizer.py` | Active; unified `UnifiedClinicalFinding` + `PriorityDimensions` + `RuleExecutionTrace`. |
| **Assessment & Review** | `backend/app/services/assessment_service.py`, `backend/app/api/assessments.py`, `alerts.py` | Persists `AssessmentRow`, `AlertRow`, `ClinicalEvidenceRow`, `AssessmentMedicationSnapshotRow`, `AlertReviewRow`, `AuditEventRow`. |
| **Frontend** | `frontend/app/safety/page.tsx`, `frontend/app/assessments/[id]/page.tsx`, `frontend/components/alert-card.tsx` | Connected to live FastAPI endpoints with Zod validation. |
| **HC-04 Competition** | `backend/app/h4/`, `backend/scripts/run_h4.py` | 100% isolated (`0.9423` primary score). |

## 2. Critical Defects Identified in `438bdc4` (Fixed in `5-A`)

1. **Broad allergy class matching (`contraindications.py`)**: `_ALLERGY_CLASS_MEMBERS` included `"aspirin"` -> NSAIDs and `"statin"` -> all statins as direct `ALLERGY-CONFIRMED-MATCH` (`high`). A shared class does not automatically establish clinical cross-reactivity. **Fix:** Restrict `_ALLERGY_CLASS_MEMBERS` to penicillin beta-lactams and handle aspirin ↔ NSAIDs as `_CROSS_REACTIVITY` caution (`uncertainty=True`).
2. **Prioritizer dimension fidelity (`prioritizer.py`)**: `context_completeness` did not distinguish `missing_required_context` on context-missing findings, and `evidence_quality` defaulted generically. **Fix:** Derive `evidence_quality` from linked evidence records or rule metadata (`curated_guideline` vs `moderate`), and surface `missing_required_context` explicitly.

## 3. File-by-File Plan for 5.10 → 5.11 → 5-W → 5.12

- **5.10 (Explainability & Review Lifecycle):**
  - Extend `backend/app/api/alerts.py` & `assessment_service.py` to support `acknowledge`, `escalate`, `dismiss`, `resolve`, and `reopen` with `reason` + `note`, preserving `previous_status -> new_status` in `AlertReviewRow` (append-only) and `AuditEventRow`, plus `GET /alerts/{alert_id}/reviews` timeline endpoint.
  - Upgrade `frontend/components/alert-card.tsx` with expandable clinical explanation, evidence/provenance panel, priority tier/urgency badges, resolve/reopen actions, and review history timeline.
- **5.11 (Unified Assessment APIs & Comparison):**
  - Add `GET /assessments/{id}/findings`, `GET /assessments/{id}/evidence`, and `GET /assessments/compare` in `backend/app/api/assessments.py` + `assessment_service.py`.
- **5-W (Clinician Experience):**
  - Connect `/assessments/[id]` with assessment comparison selector, expandable findings, and **Supported Medication Relationship Graph** (rendering only real rule/evidence edges from the assessment).
- **5.12 (Verification & Release):**
  - Full regression suite, RBAC/RLS verification, `mypy app`, `pytest -q`, `next build`, and README/release documentation update.
