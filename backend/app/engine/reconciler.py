"""Medication reconciliation.

Never merges or deletes records. Annotates conflicts and duplicates.
"""
from __future__ import annotations

from collections import defaultdict

from ..domain.enums import MedStatus
from ..domain.schemas import PatientMedicationInput, ResolvedMedication


class ReconciliationResult:
    def __init__(self) -> None:
        self.duplicate_groups: list[list[ResolvedMedication]] = []
        self.conflict_groups: list[list[ResolvedMedication]] = []
        self.active_resolved: list[ResolvedMedication] = []
        self.unresolved: list[ResolvedMedication] = []


def reconcile(
    inputs: list[PatientMedicationInput],
    resolved: list[ResolvedMedication],
) -> ReconciliationResult:
    result = ReconciliationResult()

    for r in resolved:
        status = inputs[r.input_index].status
        if status not in (MedStatus.ACTIVE, MedStatus.UNKNOWN):
            continue
        if r.med_id is None:
            result.unresolved.append(r)
        else:
            result.active_resolved.append(r)

    # Duplicate: same med_id appearing more than once in active/unknown status
    by_med: dict[str, list[ResolvedMedication]] = defaultdict(list)
    for r in resolved:
        if r.med_id is None:
            continue
        status = inputs[r.input_index].status
        if status in (MedStatus.ACTIVE, MedStatus.UNKNOWN):
            by_med[r.med_id].append(r)

    for _med_id, group in by_med.items():
        if len(group) > 1:
            strengths = {
                inputs[g.input_index].strength
                for g in group
                if inputs[g.input_index].strength
            }
            if len(strengths) > 1:
                result.conflict_groups.append(group)
            else:
                result.duplicate_groups.append(group)

    return result
