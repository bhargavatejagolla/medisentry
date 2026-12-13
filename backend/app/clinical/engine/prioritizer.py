"""Phase 5.8 — Explainable Six-Dimension Clinical Prioritization."""
from __future__ import annotations

from dataclasses import replace

from ..context import ClinicalPatientContext
from ..contracts import PriorityDimensions, UnifiedClinicalFinding


def score_finding_dimensions(
    finding: UnifiedClinicalFinding,
    context: ClinicalPatientContext,
) -> PriorityDimensions:
    """Compute six independent prioritization dimensions and a transparent priority tier."""
    severity = finding.severity.lower()
    ev_quality = (
        finding.evidence_records[0].evidence_quality
        if finding.evidence_records
        else str(finding.metadata.get("evidence_quality") or "curated_guideline")
    )

    is_ctx_missing = bool(finding.metadata.get("context_missing") or "missing" in finding.rule_code.lower())
    has_stale_or_conflict = bool(
        context.data_quality.stale_observations or context.data_quality.contradictory_information
    )
    has_missing = bool(context.data_quality.missing_context)
    context_completeness = (
        "missing_required_context"
        if is_ctx_missing
        else (
            "stale_or_conflicting"
            if has_stale_or_conflict
            else ("partial" if has_missing else "complete")
        )
    )

    if finding.metadata.get("context_missing") or "missing" in finding.rule_code.lower():
        applicability = "context_missing"
    elif finding.uncertainty or finding.identity_confidence < 0.88:
        applicability = "conditional"
    else:
        applicability = "direct"

    # Transparent policy mapping (serious findings cannot be buried by minor alerts)
    if severity == "high" and applicability == "direct" and not finding.uncertainty:
        tier = "P1_critical"
        urgency = "immediate"
        score = 95.0
        rationale = "High clinical severity with confirmed medication identity and direct patient applicability."
    elif severity == "high":
        tier = "P2_high_review"
        urgency = "prompt"
        score = 88.0
        rationale = "High clinical severity with identity or context uncertainty; keep visible and confirm before acting."
    elif severity == "moderate" and applicability == "direct":
        tier = "P3_moderate"
        urgency = "prompt"
        score = 65.0
        rationale = "Moderate clinical significance with direct applicability; review during prescribing/reconciliation."
    elif severity == "moderate":
        tier = "P3_moderate"
        urgency = "verify_context"
        score = 55.0
        rationale = "Moderate significance with partial/uncertain context; verify patient context and identity."
    else:
        tier = "P4_advisory"
        urgency = "verify_context" if applicability == "context_missing" else "routine"
        score = 30.0 if applicability == "context_missing" else 25.0
        rationale = (
            "Missing or unverified clinical context prevents confirming safety; obtain required data."
            if applicability == "context_missing"
            else "Advisory finding or intentional combination candidate for routine clinician review."
        )

    return PriorityDimensions(
        clinical_severity=severity,
        evidence_quality=ev_quality,
        patient_applicability=applicability,
        identity_confidence=round(finding.identity_confidence, 4),
        context_completeness=context_completeness,
        urgency=urgency,
        priority_tier=tier,
        priority_score=score,
        policy_rationale=rationale,
    )


def prioritize_clinical_findings(
    findings: list[UnifiedClinicalFinding],
    context: ClinicalPatientContext,
) -> list[UnifiedClinicalFinding]:
    """Attach six-dimension priority metadata and sort deterministically without burying serious findings."""
    scored: list[UnifiedClinicalFinding] = []
    for f in findings:
        dims = score_finding_dimensions(f, context)
        scored.append(replace(f, dimensions=dims))

    tier_rank = {"P1_critical": 0, "P2_high_review": 1, "P3_moderate": 2, "P4_advisory": 3}
    scored.sort(
        key=lambda f: (
            tier_rank.get(f.dimensions.priority_tier if f.dimensions else "P4_advisory", 9),
            -(f.dimensions.priority_score if f.dimensions else 0.0),
            f.rule_code,
            f.finding_id,
        )
    )
    return scored
