"""Phase 5.9.1 — Unified Deterministic Clinical Intelligence Orchestrator."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from time import perf_counter

from sqlalchemy.orm import Session

from app.db.models.medication import PatientMedicationRow
from app.db.models.patient import PatientRow

from ..context import (
    ClinicalPatientContext,
    ContextDataQuality,
    ContextDemographics,
    ContextMedicationSummary,
    build_clinical_patient_context,
)
from ..contracts import (
    DuplicateTherapyFinding,
    ExpandedMedication,
    InteractionFinding,
    RenalDoseFinding,
    RuleExecutionTrace,
    UnifiedClinicalFinding,
)
from ..duplicates import evaluate_duplicate_therapies
from ..interactions import evaluate_ingredient_interactions, expand_patient_medications
from ..polypharmacy import PolypharmacyIntelligenceReport, build_polypharmacy_intelligence
from ..renal import evaluate_renal_dose_safety
from .prioritizer import prioritize_clinical_findings


@dataclass(frozen=True, slots=True)
class ClinicalOrchestrationResult:
    context: ClinicalPatientContext
    expanded_medications: list[ExpandedMedication]
    interaction_findings: list[InteractionFinding]
    duplicate_findings: list[DuplicateTherapyFinding]
    renal_findings: list[RenalDoseFinding]
    contraindication_findings: list[UnifiedClinicalFinding]
    polypharmacy_report: PolypharmacyIntelligenceReport
    unified_findings: list[UnifiedClinicalFinding]
    traces: list[RuleExecutionTrace]
    executed_at: str
    is_incomplete: bool = False
    incomplete_reasons: tuple[str, ...] = ()


def _fallback_context(patient_row: PatientRow, now: datetime) -> ClinicalPatientContext:
    return ClinicalPatientContext(
        demographics=ContextDemographics(
            patient_id=str(patient_row.id),
            age=patient_row.age,
            weight_kg=patient_row.weight_kg,
            egfr=patient_row.egfr,
            pregnant=bool(patient_row.pregnant),
            pregnancy_status=patient_row.pregnancy_status or "unknown",
        ),
        allergy_status=patient_row.allergy_status or "unknown",
        active_allergies=(),
        inactive_or_unconfirmed_allergies=(),
        active_diagnoses=(),
        unconfirmed_diagnoses=(),
        inactive_or_resolved_diagnoses=(),
        observations=(),
        medications=ContextMedicationSummary(0, 0, 0, 0, 0),
        data_quality=ContextDataQuality(missing_context=("context_builder_failed",)),
        context_built_at=now.isoformat(),
    )


def run_clinical_orchestration(
    db: Session,
    patient_row: PatientRow,
    *,
    catalogue_version_id: str | None = None,
    reference_time: datetime | None = None,
) -> ClinicalOrchestrationResult:
    """Execute all deterministic clinical intelligence evaluators through one reproducible pipeline."""
    now = reference_time or datetime.now(UTC)
    med_rows: list[PatientMedicationRow] = list(patient_row.medications)
    unified: list[UnifiedClinicalFinding] = []
    traces: list[RuleExecutionTrace] = []
    incomplete_reasons: list[str] = []

    # Stage 1: Clinical Context Builder (protected)
    t0 = perf_counter()
    try:
        context = build_clinical_patient_context(db, patient_row, reference_time=now)
        traces.append(
            RuleExecutionTrace(
                rule_code="EVALUATOR-CONTEXT",
                rule_version="5.4.0",
                catalogue_version_id=catalogue_version_id,
                evidence_ids=(),
                triggered=True,
                executed_at=now,
                domain="context",
                outcome="triggered",
                required_inputs=("patient_row",),
                duration_ms=round((perf_counter() - t0) * 1000, 3),
            )
        )
    except Exception:
        incomplete_reasons.append("context_builder_failed")
        context = _fallback_context(patient_row, now)
        traces.append(
            RuleExecutionTrace(
                rule_code="EVALUATOR-CONTEXT",
                rule_version="5.4.0",
                catalogue_version_id=catalogue_version_id,
                evidence_ids=(),
                triggered=False,
                executed_at=now,
                domain="context",
                outcome="failed",
                required_inputs=("patient_row",),
                duration_ms=round((perf_counter() - t0) * 1000, 3),
                error_message="context_builder_failed",
            )
        )

    # Stage 2: Medication Expansion (protected)
    t0 = perf_counter()
    expanded: list[ExpandedMedication] = []
    try:
        expanded = expand_patient_medications(db, med_rows, catalogue_version_id=catalogue_version_id)
        traces.append(
            RuleExecutionTrace(
                rule_code="EVALUATOR-MED-EXPANSION",
                rule_version="5.2.0",
                catalogue_version_id=catalogue_version_id,
                evidence_ids=(),
                triggered=bool(expanded),
                executed_at=now,
                domain="medication_expansion",
                outcome="triggered" if expanded else "not_triggered",
                required_inputs=("patient_medications",),
                duration_ms=round((perf_counter() - t0) * 1000, 3),
            )
        )
    except Exception:
        incomplete_reasons.append("medication_expansion_failed")
        traces.append(
            RuleExecutionTrace(
                rule_code="EVALUATOR-MED-EXPANSION",
                rule_version="5.2.0",
                catalogue_version_id=catalogue_version_id,
                evidence_ids=(),
                triggered=False,
                executed_at=now,
                domain="medication_expansion",
                outcome="failed",
                required_inputs=("patient_medications",),
                duration_ms=round((perf_counter() - t0) * 1000, 3),
                error_message="medication_expansion_failed",
            )
        )

    active_expanded = [m for m in expanded if m.status not in ("discontinued", "historical")]

    # Stage 3: Interactions
    interactions: list[InteractionFinding] = []
    t0 = perf_counter()
    try:
        if len(active_expanded) < 2:
            traces.append(
                RuleExecutionTrace(
                    rule_code="EVALUATOR-INTERACTIONS",
                    rule_version="5.2.0",
                    catalogue_version_id=catalogue_version_id,
                    evidence_ids=(),
                    triggered=False,
                    executed_at=now,
                    domain="interaction",
                    outcome="skipped",
                    required_inputs=("active_medications>=2",),
                    duration_ms=round((perf_counter() - t0) * 1000, 3),
                    skipped_reason="Fewer than 2 active medications to evaluate pairwise interactions.",
                )
            )
        else:
            interactions = evaluate_ingredient_interactions(db, expanded)
            dur = round((perf_counter() - t0) * 1000, 3)
            traces.append(
                RuleExecutionTrace(
                    rule_code="EVALUATOR-INTERACTIONS",
                    rule_version="5.2.0",
                    catalogue_version_id=catalogue_version_id,
                    evidence_ids=tuple(
                        dict.fromkeys(e.evidence_id for f in interactions for e in f.evidence_records)
                    ),
                    triggered=bool(interactions),
                    executed_at=now,
                    domain="interaction",
                    outcome="triggered" if interactions else "not_triggered",
                    required_inputs=("active_medications>=2", "approved_evidence"),
                    duration_ms=dur,
                )
            )
    except Exception:
        incomplete_reasons.append("interaction_evaluator_failed")
        traces.append(
            RuleExecutionTrace(
                rule_code="EVALUATOR-INTERACTIONS",
                rule_version="5.2.0",
                catalogue_version_id=catalogue_version_id,
                evidence_ids=(),
                triggered=False,
                executed_at=now,
                domain="interaction",
                outcome="failed",
                required_inputs=("active_medications>=2",),
                duration_ms=round((perf_counter() - t0) * 1000, 3),
                error_message="interaction_evaluator_failed",
            )
        )

    # Stage 4: Duplicates
    duplicates: list[DuplicateTherapyFinding] = []
    t0 = perf_counter()
    try:
        if len(active_expanded) < 2:
            traces.append(
                RuleExecutionTrace(
                    rule_code="EVALUATOR-DUPLICATES",
                    rule_version="5.3.0",
                    catalogue_version_id=catalogue_version_id,
                    evidence_ids=(),
                    triggered=False,
                    executed_at=now,
                    domain="duplicate",
                    outcome="skipped",
                    required_inputs=("active_medications>=2",),
                    duration_ms=round((perf_counter() - t0) * 1000, 3),
                    skipped_reason="Fewer than 2 active medications to evaluate duplicates.",
                )
            )
        else:
            duplicates = evaluate_duplicate_therapies(db, expanded, med_rows=med_rows)
            dur = round((perf_counter() - t0) * 1000, 3)
            traces.append(
                RuleExecutionTrace(
                    rule_code="EVALUATOR-DUPLICATES",
                    rule_version="5.3.0",
                    catalogue_version_id=catalogue_version_id,
                    evidence_ids=(),
                    triggered=bool(duplicates),
                    executed_at=now,
                    domain="duplicate",
                    outcome="triggered" if duplicates else "not_triggered",
                    required_inputs=("active_medications>=2",),
                    duration_ms=dur,
                )
            )
    except Exception:
        incomplete_reasons.append("duplicate_evaluator_failed")
        traces.append(
            RuleExecutionTrace(
                rule_code="EVALUATOR-DUPLICATES",
                rule_version="5.3.0",
                catalogue_version_id=catalogue_version_id,
                evidence_ids=(),
                triggered=False,
                executed_at=now,
                domain="duplicate",
                outcome="failed",
                required_inputs=("active_medications>=2",),
                duration_ms=round((perf_counter() - t0) * 1000, 3),
                error_message="duplicate_evaluator_failed",
            )
        )

    # Stage 5: Renal
    renal: list[RenalDoseFinding] = []
    t0 = perf_counter()
    try:
        renal = evaluate_renal_dose_safety(context, expanded, med_rows=med_rows)
        dur = round((perf_counter() - t0) * 1000, 3)
        traces.append(
            RuleExecutionTrace(
                rule_code="EVALUATOR-RENAL",
                rule_version="5.5.0",
                catalogue_version_id=catalogue_version_id,
                evidence_ids=(),
                triggered=bool(renal),
                executed_at=now,
                domain="renal",
                outcome="triggered" if renal else "not_triggered",
                required_inputs=("active_medications", "egfr"),
                duration_ms=dur,
            )
        )
    except Exception:
        incomplete_reasons.append("renal_evaluator_failed")
        traces.append(
            RuleExecutionTrace(
                rule_code="EVALUATOR-RENAL",
                rule_version="5.5.0",
                catalogue_version_id=catalogue_version_id,
                evidence_ids=(),
                triggered=False,
                executed_at=now,
                domain="renal",
                outcome="failed",
                required_inputs=("active_medications", "egfr"),
                duration_ms=round((perf_counter() - t0) * 1000, 3),
                error_message="renal_evaluator_failed",
            )
        )

    # Stage 6: Contraindications (allergy, pregnancy, age/weight, condition)
    contraindications: list[UnifiedClinicalFinding] = []
    t0 = perf_counter()
    try:
        from ..contraindications import evaluate_patient_contraindications

        contraindications = evaluate_patient_contraindications(context, expanded, med_rows=med_rows)
        dur = round((perf_counter() - t0) * 1000, 3)
        traces.append(
            RuleExecutionTrace(
                rule_code="EVALUATOR-CONTRAINDICATIONS",
                rule_version="5.6.0",
                catalogue_version_id=catalogue_version_id,
                evidence_ids=(),
                triggered=bool(contraindications),
                executed_at=now,
                domain="contraindication",
                outcome="triggered" if contraindications else "not_triggered",
                required_inputs=("allergies", "pregnancy_status", "age", "active_diagnoses"),
                duration_ms=dur,
            )
        )
    except Exception:
        incomplete_reasons.append("contraindication_evaluator_failed")
        traces.append(
            RuleExecutionTrace(
                rule_code="EVALUATOR-CONTRAINDICATIONS",
                rule_version="5.6.0",
                catalogue_version_id=catalogue_version_id,
                evidence_ids=(),
                triggered=False,
                executed_at=now,
                domain="contraindication",
                outcome="failed",
                required_inputs=("allergies", "pregnancy_status", "age", "active_diagnoses"),
                duration_ms=round((perf_counter() - t0) * 1000, 3),
                error_message="contraindication_evaluator_failed",
            )
        )

    # Stage 7: Polypharmacy (protected)
    t0 = perf_counter()
    try:
        polypharmacy = build_polypharmacy_intelligence(
            context,
            expanded,
            interactions=interactions,
            duplicates=duplicates,
            contraindications=contraindications,
        )
        traces.append(
            RuleExecutionTrace(
                rule_code="EVALUATOR-POLYPHARMACY",
                rule_version="5.7.0",
                catalogue_version_id=catalogue_version_id,
                evidence_ids=(),
                triggered=polypharmacy.is_polypharmacy,
                executed_at=now,
                domain="polypharmacy",
                outcome="triggered" if polypharmacy.is_polypharmacy else "not_triggered",
                required_inputs=("active_medications", "age"),
                duration_ms=round((perf_counter() - t0) * 1000, 3),
            )
        )
    except Exception:
        incomplete_reasons.append("polypharmacy_evaluator_failed")
        polypharmacy = PolypharmacyIntelligenceReport(
            active_medication_count=len(active_expanded),
            therapeutic_class_count=0,
            is_polypharmacy=False,
            is_hyper_polypharmacy=False,
            age_at_risk=False,
            duplicate_finding_count=len(duplicates),
            interaction_finding_count=len(interactions),
            contraindication_finding_count=len(contraindications),
            monitoring_requirements=(),
            reasoning_chain=("Polypharmacy evaluator failed; summary incomplete.",),
            disclaimer="Polypharmacy analysis incomplete due to evaluator failure.",
        )
        traces.append(
            RuleExecutionTrace(
                rule_code="EVALUATOR-POLYPHARMACY",
                rule_version="5.7.0",
                catalogue_version_id=catalogue_version_id,
                evidence_ids=(),
                triggered=False,
                executed_at=now,
                domain="polypharmacy",
                outcome="failed",
                required_inputs=("active_medications", "age"),
                duration_ms=round((perf_counter() - t0) * 1000, 3),
                error_message="polypharmacy_evaluator_failed",
            )
        )

    # Collect per-rule triggered traces + unified findings
    for f in interactions:
        fid = f"DDI:{f.rule_code}:{'+'.join(f.involved_medication_ids)}"
        unified.append(
            UnifiedClinicalFinding(
                finding_id=fid,
                domain="interaction",
                issue_type="interaction",
                severity=f.severity,
                rule_code=f.rule_code,
                rule_version=f.rule_version,
                title=f"{f.ingredient_a.title()} + {f.ingredient_b.title()} interaction",
                explanation=f.explanation,
                suggested_action=f.suggested_action,
                limitations=f.limitations,
                involved_medication_names=f.involved_medication_names,
                involved_medication_ids=f.involved_medication_ids,
                identity_confidence=f.identity_confidence,
                uncertainty=f.uncertainty,
                evidence_records=f.evidence_records,
                metadata={
                    "ingredients": [f.ingredient_a, f.ingredient_b, *f.additional_ingredients],
                    "clinical_significance": f.clinical_significance,
                    "mechanism": f.mechanism,
                },
            )
        )
        traces.append(
            RuleExecutionTrace(
                rule_code=f.rule_code,
                rule_version=f.rule_version,
                catalogue_version_id=catalogue_version_id,
                evidence_ids=tuple(e.evidence_id for e in f.evidence_records),
                triggered=True,
                executed_at=now,
                domain="interaction",
            )
        )

    for d in duplicates:
        d_title = (
            f"Duplicate ingredient: {d.shared_ingredient.title()}"
            if d.shared_ingredient
            else f"Therapeutic class candidate: {(d.shared_class or 'same class').replace('_', ' ').title()}"
        )
        if d.duplicate_category == "total_daily_dose_review" and d.shared_ingredient:
            d_title = f"Total daily dose review: {d.shared_ingredient.title()}"
        unified.append(
            UnifiedClinicalFinding(
                finding_id=d.finding_id,
                domain="duplicate",
                issue_type="duplicate",
                severity=d.severity,
                rule_code=d.rule_code,
                rule_version=d.rule_version,
                title=d_title,
                explanation=d.explanation,
                suggested_action=d.suggested_action,
                limitations=d.limitations,
                involved_medication_names=d.involved_medication_names,
                involved_medication_ids=d.involved_medication_ids,
                identity_confidence=d.identity_confidence,
                uncertainty=d.uncertainty,
                metadata={
                    "duplicate_category": d.duplicate_category,
                    "shared_ingredient": d.shared_ingredient,
                    "shared_class": d.shared_class,
                    "strengths_detected": list(d.strengths_detected),
                    "prescribers": list(d.prescribers),
                    "sources": list(d.sources),
                    "is_intentional_combination_candidate": d.is_intentional_combination_candidate,
                    "intentional_rationale": d.intentional_rationale,
                    "estimated_total_daily_mg": d.estimated_total_daily_mg,
                    "daily_limit_mg": d.daily_limit_mg,
                },
            )
        )
        traces.append(
            RuleExecutionTrace(
                rule_code=d.rule_code,
                rule_version=d.rule_version,
                catalogue_version_id=catalogue_version_id,
                evidence_ids=(),
                triggered=True,
                executed_at=now,
                domain="duplicate",
            )
        )

    for r in renal:
        unified.append(
            UnifiedClinicalFinding(
                finding_id=r.finding_id,
                domain="renal",
                issue_type="renal",
                severity=r.severity,
                rule_code=r.rule_code,
                rule_version=r.rule_version,
                title=f"Renal safety ({r.renal_category.replace('_', ' ')}): {r.ingredient.title()}",
                explanation=r.explanation,
                suggested_action=r.suggested_action,
                limitations=r.limitations,
                involved_medication_names=(r.medication_name,),
                involved_medication_ids=(r.medication_id,),
                identity_confidence=r.identity_confidence,
                uncertainty=r.uncertainty,
                metadata={
                    "renal_category": r.renal_category,
                    "ingredient": r.ingredient,
                    "patient_egfr": r.patient_egfr,
                    "egfr_threshold": r.egfr_threshold,
                    "egfr_is_stale": r.egfr_is_stale,
                    "estimated_daily_mg": r.estimated_daily_mg,
                    "recommended_max_daily_mg": r.recommended_max_daily_mg,
                    "context_missing": r.renal_category == "missing_renal_context",
                },
            )
        )
        traces.append(
            RuleExecutionTrace(
                rule_code=r.rule_code,
                rule_version=r.rule_version,
                catalogue_version_id=catalogue_version_id,
                evidence_ids=(),
                triggered=True,
                executed_at=now,
                domain="renal",
            )
        )

    for c in contraindications:
        unified.append(c)
        traces.append(
            RuleExecutionTrace(
                rule_code=c.rule_code,
                rule_version=c.rule_version,
                catalogue_version_id=catalogue_version_id,
                evidence_ids=(),
                triggered=True,
                executed_at=now,
                domain=c.domain,
            )
        )

    # Stage 8: Prioritization (protected)
    t0 = perf_counter()
    try:
        prioritized = prioritize_clinical_findings(unified, context)
        traces.append(
            RuleExecutionTrace(
                rule_code="EVALUATOR-PRIORITIZER",
                rule_version="5.8.0",
                catalogue_version_id=catalogue_version_id,
                evidence_ids=(),
                triggered=bool(prioritized),
                executed_at=now,
                domain="prioritizer",
                outcome="triggered" if prioritized else "not_triggered",
                required_inputs=("unified_findings", "context"),
                duration_ms=round((perf_counter() - t0) * 1000, 3),
            )
        )
    except Exception:
        incomplete_reasons.append("prioritizer_failed")
        prioritized = unified
        traces.append(
            RuleExecutionTrace(
                rule_code="EVALUATOR-PRIORITIZER",
                rule_version="5.8.0",
                catalogue_version_id=catalogue_version_id,
                evidence_ids=(),
                triggered=False,
                executed_at=now,
                domain="prioritizer",
                outcome="failed",
                required_inputs=("unified_findings", "context"),
                duration_ms=round((perf_counter() - t0) * 1000, 3),
                error_message="prioritizer_failed",
            )
        )

    return ClinicalOrchestrationResult(
        context=context,
        expanded_medications=expanded,
        interaction_findings=interactions,
        duplicate_findings=duplicates,
        renal_findings=renal,
        contraindication_findings=contraindications,
        polypharmacy_report=polypharmacy,
        unified_findings=prioritized,
        traces=traces,
        executed_at=now.isoformat(),
        is_incomplete=bool(incomplete_reasons),
        incomplete_reasons=tuple(incomplete_reasons),
    )
