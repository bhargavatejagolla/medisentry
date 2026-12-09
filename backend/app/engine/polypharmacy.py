"""Polypharmacy review and deprescribing consideration.

HC-04 stretch goal: "A deprescribing suggestion for polypharmacy patients,
with the reasoning chain shown."

We build the reasoning chain. We surface candidates. We do NOT recommend
a specific deprescribing action. Every claim is traceable to reference data
or patient context that was actually recorded.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Any

from ..domain.reference import ReferenceData
from ..domain.schemas import (
    Alert,
    DeprescribingCandidate,
    Patient,
    PolypharmacyReview,
    ResolvedMedication,
)

# Thresholds (from HC-04 problem context: "elderly patients on 8+ drugs")
POLYPHARMACY_ACTIVE_MED_COUNT = 8
ELDERLY_POLYPHARMACY_MIN = 5
ELDERLY_AGE = 65


def review_polypharmacy(
    ref: ReferenceData,
    patient: Patient,
    resolved: list[ResolvedMedication],
    alerts: list[Alert],
) -> PolypharmacyReview | None:
    active = [r for r in resolved if r.med_id is not None]
    active_count = len(active)

    age_at_risk = patient.age is not None and patient.age >= ELDERLY_AGE
    is_polypharmacy = active_count >= POLYPHARMACY_ACTIVE_MED_COUNT or (
        age_at_risk and active_count >= ELDERLY_POLYPHARMACY_MIN
    )

    if not is_polypharmacy:
        return None

    # --- Group by therapeutic class ---
    class_groups: dict[str, list[ResolvedMedication]] = defaultdict(list)
    for r in active:
        if r.med_id is None:
            continue
        med = ref.medications.get(r.med_id)
        if med and med.drug_class:
            class_groups[med.drug_class].append(r)

    therapeutic_class_count = len(class_groups)

    # --- Duplicate therapeutic classes (>=2 meds in same class) ---
    duplicate_class_groups: list[dict[str, Any]] = []
    for cls, meds in class_groups.items():
        if len(meds) >= 2:
            duplicate_class_groups.append(
                {
                    "drug_class": cls,
                    "medications": [m.generic_name or m.original_name for m in meds],
                }
            )

    # --- Renal & interaction alerts ---
    renal_alerts = [a for a in alerts if a.issue_type.value == "renal"]
    renal_concern_count = len(renal_alerts)

    interaction_alerts = [a for a in alerts if a.issue_type.value == "interaction"]
    interaction_alert_count = len(interaction_alerts)

    # --- Build deprescribing candidates (evidence only, no recommendation) ---
    candidates: list[DeprescribingCandidate] = []

    # 1. Duplicate therapeutic class -> each med in a duplicated class becomes a candidate
    for group in duplicate_class_groups:
        for name in group["medications"]:
            r_match = next(
                (x for x in active if (x.generic_name or x.original_name) == name),
                None,
            )
            if r_match and r_match.med_id:
                candidates.append(
                    DeprescribingCandidate(
                        med_id=r_match.med_id,
                        generic_name=name,
                        category="duplicate_class",
                        evidence=(
                            f"Patient is on more than one {group['drug_class']}. "
                            "Confirm each entry is clinically intentional."
                        ),
                        reference_ids=[f"class:{group['drug_class']}"],
                    )
                )

    # 2. Renal concerns -> candidate for review
    for a in renal_alerts:
        for med_id, name in zip(a.med_ids, a.med_names, strict=False):
            candidates.append(
                DeprescribingCandidate(
                    med_id=med_id,
                    generic_name=name,
                    category="renal_concern",
                    evidence=f"Renal safety flag raised: {a.suggested_action}",
                    reference_ids=[a.rule_id],
                )
            )

    # 3. High-severity interactions -> both meds become candidates for review
    for a in interaction_alerts:
        if a.severity.value != "high":
            continue
        for med_id, name in zip(a.med_ids, a.med_names, strict=False):
            candidates.append(
                DeprescribingCandidate(
                    med_id=med_id,
                    generic_name=name,
                    category="interaction_risk",
                    evidence=(
                        f"High-severity interaction rule {a.rule_id} "
                        "involves this medication."
                    ),
                    reference_ids=[a.rule_id],
                )
            )

    # Dedupe candidates by (med_id, category)
    seen: set[tuple[str, str]] = set()
    unique_candidates: list[DeprescribingCandidate] = []
    for c in candidates:
        key = (c.med_id, c.category)
        if key in seen:
            continue
        seen.add(key)
        unique_candidates.append(c)

    # --- Reasoning chain (evidence-based narrative) ---
    chain: list[str] = [f"Patient has {active_count} active medications."]
    if age_at_risk:
        chain.append(
            f"Age {patient.age} meets elderly polypharmacy threshold (>={ELDERLY_AGE})."
        )
    chain.append(f"Medications span {therapeutic_class_count} therapeutic class(es).")
    if duplicate_class_groups:
        classes = ", ".join(g["drug_class"] for g in duplicate_class_groups)
        chain.append(f"Therapeutic duplication detected in: {classes}.")
    if renal_concern_count:
        egfr_str = str(patient.egfr) if patient.egfr is not None else "unknown"
        chain.append(
            f"{renal_concern_count} renal safety concern(s) raised against "
            f"recorded eGFR {egfr_str}."
        )
    if interaction_alert_count:
        chain.append(
            f"{interaction_alert_count} interaction alert(s) fired among "
            "current medications."
        )
    if unique_candidates:
        chain.append(
            f"{len(unique_candidates)} medication(s) surfaced as review candidates."
        )
    chain.append(
        "This medication profile is a candidate for comprehensive medication review."
    )

    return PolypharmacyReview(
        is_polypharmacy=True,
        active_medication_count=active_count,
        therapeutic_class_count=therapeutic_class_count,
        age_at_risk=age_at_risk,
        duplicate_class_groups=duplicate_class_groups,
        renal_concern_count=renal_concern_count,
        interaction_alert_count=interaction_alert_count,
        deprescribing_candidates=unique_candidates,
        reasoning_chain=chain,
    )
