"""Phase 5.7 — Evidence-Backed Polypharmacy & Monitoring Intelligence."""
from __future__ import annotations

from dataclasses import dataclass

from .context import ClinicalPatientContext
from .contracts import DuplicateTherapyFinding, ExpandedMedication, InteractionFinding, UnifiedClinicalFinding

_MONITORING_GROUPS: tuple[tuple[str, tuple[str, ...], str], ...] = (
    ("INR & bleeding signs", ("warfarin",), "Monitor INR and clinical bleeding signs, especially with concurrent antiplatelets or NSAIDs."),
    ("Serum potassium & renal function (Cr/eGFR)", ("enalapril", "ramipril", "lisinopril", "losartan", "telmisartan", "spironolactone", "furosemide"), "Monitor serum potassium and renal function (eGFR/creatinine), especially when RAAS blockers and diuretics are combined."),
    ("Renal function (eGFR) & B12", ("metformin",), "Monitor eGFR periodically (every 3–6 months if <60) and vitamin B12 on long-term therapy."),
    ("Liver enzymes & muscle symptoms", ("atorvastatin", "simvastatin", "rosuvastatin"), "Review baseline hepatic panel and assess for myopathy if interacting drugs are added."),
)


@dataclass(frozen=True, slots=True)
class MonitoringRequirement:
    monitoring_focus: str
    medications: tuple[str, ...]
    guidance: str


@dataclass(frozen=True, slots=True)
class PolypharmacyIntelligenceReport:
    active_medication_count: int
    therapeutic_class_count: int
    is_polypharmacy: bool
    is_hyper_polypharmacy: bool
    age_at_risk: bool
    duplicate_finding_count: int
    interaction_finding_count: int
    contraindication_finding_count: int
    monitoring_requirements: tuple[MonitoringRequirement, ...]
    reasoning_chain: tuple[str, ...]
    disclaimer: str


def build_polypharmacy_intelligence(
    context: ClinicalPatientContext,
    expanded_meds: list[ExpandedMedication],
    *,
    interactions: list[InteractionFinding],
    duplicates: list[DuplicateTherapyFinding],
    contraindications: list[UnifiedClinicalFinding],
) -> PolypharmacyIntelligenceReport:
    """Summarize medication burden and evidence-supported monitoring requirements descriptively."""
    active_meds = [m for m in expanded_meds if m.status not in ("discontinued", "historical")]
    active_count = len(active_meds)
    unique_ings = {ing for m in active_meds for ing in m.ingredients}

    # Count distinct classes from duplicate/fallback class map where available
    from .duplicates import _INGREDIENT_CLASS_FALLBACK

    classes = {_INGREDIENT_CLASS_FALLBACK.get(ing, ing) for ing in unique_ings}

    monitoring: list[MonitoringRequirement] = []
    for focus, target_ings, guidance in _MONITORING_GROUPS:
        matched_meds = tuple(
            dict.fromkeys(
                m.original_name
                for m in active_meds
                if any(ing in target_ings for ing in m.ingredients)
            )
        )
        if matched_meds:
            monitoring.append(
                MonitoringRequirement(
                    monitoring_focus=focus,
                    medications=matched_meds,
                    guidance=guidance,
                )
            )

    age = context.demographics.age
    age_at_risk = age is not None and age >= 65
    is_poly = active_count >= 5
    is_hyper = active_count >= 8

    chain = [
        f"Active evaluated medications: {active_count} across {len(classes)} therapeutic/ingredient groups.",
        f"Concurrent findings: {len(interactions)} interaction(s), {len(duplicates)} duplicate(s), {len(contraindications)} patient-context contraindication(s).",
    ]
    if age_at_risk:
        chain.append(f"Patient age ({age}y >= 65y) increases vulnerability to cumulative anticholinergic, renal, and fall risks.")
    if monitoring:
        chain.append(
            f"Shared monitoring requirements identified across {len(monitoring)} clinical domain(s): "
            + ", ".join(m.monitoring_focus for m in monitoring)
            + "."
        )
    if context.data_quality.missing_context:
        chain.append("Missing context affecting completeness: " + ", ".join(context.data_quality.missing_context) + ".")

    return PolypharmacyIntelligenceReport(
        active_medication_count=active_count,
        therapeutic_class_count=len(classes),
        is_polypharmacy=is_poly,
        is_hyper_polypharmacy=is_hyper,
        age_at_risk=age_at_risk,
        duplicate_finding_count=len(duplicates),
        interaction_finding_count=len(interactions),
        contraindication_finding_count=len(contraindications),
        monitoring_requirements=tuple(monitoring),
        reasoning_chain=tuple(chain),
        disclaimer=(
            "Polypharmacy and monitoring indicators are descriptive decision-support summaries, not a standalone diagnosis; "
            "deprescribing decisions require clinician and patient review."
        ),
    )
