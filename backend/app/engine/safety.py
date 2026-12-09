"""Deterministic safety engine.

Emits ONLY what the reference supports.
If a flag exists but no rule does -> review_recommended, never fabricated severity.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Any

from ..domain.enums import IssueType, Severity
from ..domain.reference import ReferenceData
from ..domain.schemas import Alert, Patient, ResolvedMedication
from .reconciler import ReconciliationResult


def _mk_alert(
    issue_type: IssueType,
    severity: Severity,
    rule_id: str,
    reference_version: str,
    med_ids: list[str],
    med_names: list[str],
    confidences: list[float],
    suggested_action: str,
    context: dict[str, Any],
    limitations: str = "",
) -> Alert:
    uncertainty = any(c < 0.92 for c in confidences) or (
        len(med_ids) < 2 and issue_type == IssueType.INTERACTION
    )
    return Alert(
        issue_type=issue_type,
        severity=severity,
        rule_id=rule_id,
        reference_version=reference_version,
        med_ids=med_ids,
        med_names=med_names,
        match_confidences=confidences,
        uncertainty=uncertainty,
        patient_context_used=context,
        suggested_action=suggested_action,
        limitations=limitations,
    )


def _active_resolved(resolved: list[ResolvedMedication]) -> list[ResolvedMedication]:
    return [r for r in resolved if r.med_id is not None]


def check_interactions(
    ref: ReferenceData,
    patient: Patient,
    resolved: list[ResolvedMedication],
) -> list[Alert]:
    alerts: list[Alert] = []
    active = _active_resolved(resolved)

    for i in range(len(active)):
        for j in range(i + 1, len(active)):
            a, b = active[i], active[j]
            if a.med_id is None or b.med_id is None:
                continue
            m1, m2 = sorted((a.med_id, b.med_id))
            rules = ref.interactions.get((m1, m2), [])
            for rule in rules:
                alerts.append(
                    _mk_alert(
                        issue_type=IssueType.INTERACTION,
                        severity=rule.severity,
                        rule_id=rule.rule_id,
                        reference_version=rule.reference_version,
                        med_ids=[a.med_id, b.med_id],
                        med_names=[
                            a.generic_name or a.original_name,
                            b.generic_name or b.original_name,
                        ],
                        confidences=[a.confidence, b.confidence],
                        suggested_action=rule.suggested_action
                        or "Review the combination per local clinical protocol.",
                        context={
                            "age": patient.age,
                            "egfr": patient.egfr,
                            "pregnant": patient.pregnant,
                        },
                        limitations=(
                            f"Medication identities resolved at confidence "
                            f"{a.confidence:.2f} and {b.confidence:.2f}. "
                            f"Medication list may be incomplete."
                        ),
                    )
                )
    return alerts


def check_renal(
    ref: ReferenceData,
    patient: Patient,
    resolved: list[ResolvedMedication],
) -> list[Alert]:
    alerts: list[Alert] = []
    active = _active_resolved(resolved)

    for r in active:
        if r.med_id is None:
            continue
        med = ref.medications.get(r.med_id)
        if not med:
            continue

        rules = ref.renal_rules.get(r.med_id, [])
        if rules:
            for rule in rules:
                if patient.egfr is not None and patient.egfr < rule.egfr_threshold:
                    alerts.append(
                        _mk_alert(
                            issue_type=IssueType.RENAL,
                            severity=rule.severity,
                            rule_id=rule.rule_id,
                            reference_version=rule.reference_version,
                            med_ids=[r.med_id],
                            med_names=[med.generic_name],
                            confidences=[r.confidence],
                            suggested_action=rule.suggested_action
                            or "Review dose for renal function per local protocol.",
                            context={
                                "egfr": patient.egfr,
                                "threshold": rule.egfr_threshold,
                            },
                            limitations="Renal threshold from reference data.",
                        )
                    )
        elif med.renal_adjustment_flag and (
            patient.egfr is not None and patient.egfr < 60
        ):
            # Flag exists but NO rule -> review_recommended, never invented severity
            alerts.append(
                _mk_alert(
                    issue_type=IssueType.RENAL,
                    severity=Severity.REVIEW_RECOMMENDED,
                    rule_id="renal_flag_only",
                    reference_version=ref.version,
                    med_ids=[r.med_id],
                    med_names=[med.generic_name],
                    confidences=[r.confidence],
                    suggested_action=(
                        "Renal-adjustment flag present. Verify dose for "
                        "this patient's kidney function per local protocol."
                    ),
                    context={"egfr": patient.egfr, "threshold": 60},
                    limitations=(
                        "No specific renal threshold rule exists in the "
                        "reference for this medication."
                    ),
                )
            )
    return alerts


def check_contraindications(
    ref: ReferenceData,
    patient: Patient,
    resolved: list[ResolvedMedication],
) -> list[Alert]:
    alerts: list[Alert] = []
    active = _active_resolved(resolved)

    for r in active:
        if r.med_id is None:
            continue
        rules = ref.contraindication_rules.get(r.med_id, [])
        for rule in rules:
            triggered = False
            if rule.condition.lower() == "pregnancy" and patient.pregnant:
                triggered = True
            if rule.condition.lower() in {d.lower() for d in patient.diagnoses}:
                triggered = True
            if triggered:
                alerts.append(
                    _mk_alert(
                        issue_type=IssueType.CONTRAINDICATION,
                        severity=rule.severity,
                        rule_id=rule.rule_id,
                        reference_version=rule.reference_version,
                        med_ids=[r.med_id],
                        med_names=[r.generic_name or r.original_name],
                        confidences=[r.confidence],
                        suggested_action=rule.suggested_action
                        or "Review contraindication per local protocol.",
                        context={"condition": rule.condition},
                        limitations="Contraindication mapping from reference.",
                    )
                )
    return alerts


def check_duplicates(
    ref: ReferenceData,
    reconciler: ReconciliationResult,
) -> list[Alert]:
    alerts: list[Alert] = []

    # 1. Exact duplicate ingredient (same med_id, same or unspecified strength)
    for group in reconciler.duplicate_groups:
        names = [g.generic_name or g.original_name for g in group]
        confs = [g.confidence for g in group]
        alerts.append(
            _mk_alert(
                issue_type=IssueType.DUPLICATE,
                severity=Severity.REVIEW_RECOMMENDED,
                rule_id="duplicate_ingredient",
                reference_version=ref.version,
                med_ids=[g.med_id for g in group if g.med_id],
                med_names=names,
                confidences=confs,
                suggested_action=(
                    "Verify whether this is an intentional duplicate entry or "
                    "a reconciliation error."
                ),
                context={"count": len(group)},
                limitations="Detected by same resolved ingredient.",
            )
        )

    # 2. Conflicting strengths on same ingredient
    for group in reconciler.conflict_groups:
        names = [g.generic_name or g.original_name for g in group]
        confs = [g.confidence for g in group]
        alerts.append(
            _mk_alert(
                issue_type=IssueType.DUPLICATE,
                severity=Severity.MODERATE,
                rule_id="conflicting_strengths",
                reference_version=ref.version,
                med_ids=[g.med_id for g in group if g.med_id],
                med_names=names,
                confidences=confs,
                suggested_action=(
                    "Conflicting strengths recorded for the same ingredient. "
                    "Reconcile active dose with the prescriber."
                ),
                context={"count": len(group)},
                limitations="Detected by same resolved ingredient with differing strengths.",
            )
        )

    # 3. Same therapeutic class across distinct active ingredients
    by_class: dict[str, list[ResolvedMedication]] = defaultdict(list)
    for r in reconciler.active_resolved:
        if r.med_id is None:
            continue
        med = ref.medications.get(r.med_id)
        if med and med.drug_class:
            by_class[med.drug_class.lower()].append(r)

    for drug_class, group in by_class.items():
        distinct_ids = {g.med_id for g in group if g.med_id}
        if len(distinct_ids) > 1:
            alerts.append(
                _mk_alert(
                    issue_type=IssueType.DUPLICATE,
                    severity=Severity.REVIEW_RECOMMENDED,
                    rule_id="duplicate_therapeutic_class",
                    reference_version=ref.version,
                    med_ids=[g.med_id for g in group if g.med_id],
                    med_names=[g.generic_name or g.original_name for g in group],
                    confidences=[g.confidence for g in group],
                    suggested_action=(
                        f"Multiple agents in class '{drug_class}'. Confirm "
                        "whether combination is intentional or duplicate therapy."
                    ),
                    context={"drug_class": drug_class, "count": len(distinct_ids)},
                    limitations="Detected by shared therapeutic class in reference.",
                )
            )

    return alerts
