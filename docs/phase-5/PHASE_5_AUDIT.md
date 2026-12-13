# MediSentry — Phase 5.0 Clinical Engine Audit & Architecture

**Baseline commit:** `53be525` (`main`)

## 1. Existing Component Audit

| Component | Current State | Phase 5.0–5.2 Action |
| --- | --- | --- |
| `backend/app/engine/pipeline.py` & `safety.py` | Evaluates in-memory `ReferenceData` pairs | Preserve pure-Python compatibility; augment via governed DB ingredient-interaction evaluator in `assessment_service.py` |
| `backend/app/db/models/safety.py` (`AssessmentRow`, `AlertRow`, `ClinicalEvidenceRow`, `AlertReviewRow`) | Tables exist; `ClinicalEvidenceRow` is not yet populated during `run_and_persist_assessment()` | Populate `ClinicalEvidenceRow` per alert; add governed `ClinicalSourceRow`, `ClinicalEvidenceRegistryRow`, `ClinicalRuleRow`, `ClinicalRuleEvidenceRow`, and `DrugInteractionRuleRow` |
| `backend/app/db/models/medication.py` (`MedicationConceptIngredientRow`, `ProductIngredientStrengthRow`) | Multi-ingredient composition already modeled | Use for combination-product ingredient expansion in `clinical/interactions.py` |
| `backend/app/h4/` | Isolated official HC-04 competition pipeline | **Keep 100% isolated** |
| `frontend/app/assessments/[id]/page.tsx` & `alert-card.tsx` | Displays alerts & reviews without governed evidence records | Surface linked `evidence_records` and add `/safety` Interaction Intelligence & Evidence Explorer workspace |

## 2. Reproducibility & Safety Guarantees

- Only `approved` evidence records and `approved` interaction rules may produce authoritative interaction findings.
- Combination product ingredients are expanded across **distinct** medication entries; ingredients within the same combination product never trigger self-interactions.
- Missing clinical context or unresolved medication identities are surfaced explicitly as limitations rather than treated as negative findings.
