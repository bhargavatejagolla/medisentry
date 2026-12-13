from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations

from .reference import H4Reference
from .resolver import ResolvedEntry

SEVERITY_RANK = {
    "contraindicated": 4,
    "major": 3,
    "moderate": 2,
    "minor": 1,
}


@dataclass(frozen=True, slots=True)
class H4Alert:
    patient_id: str
    issue_type: str
    severity: str
    drugs_involved: str
    suggested_action: str
    confidence: float


def evaluate_patient_h4(
    *,
    patient_id: str,
    entries: list[ResolvedEntry],
    egfr: float | None,
    is_pregnant: bool,
    active_conditions: set[str],
    ref: H4Reference,
    suppress_minor: bool = True,
) -> list[H4Alert]:
    """Deterministic H4 safety engine matching the official reference rules."""
    active_entries = [e for e in entries if e.generics and not e.is_stopped]
    all_generics: set[str] = set()
    entry_conf_by_drug: dict[str, float] = {}
    entry_count_by_drug: dict[str, int] = {}

    for entry in active_entries:
        seen_in_entry: set[str] = set()
        for g in entry.generics:
            all_generics.add(g)
            entry_conf_by_drug[g] = min(entry_conf_by_drug.get(g, 1.0), entry.confidence)
            if g not in seen_in_entry:
                entry_count_by_drug[g] = entry_count_by_drug.get(g, 0) + 1
                seen_in_entry.add(g)

    dedup: dict[tuple[str, frozenset[str]], H4Alert] = {}

    def _add_alert(alert: H4Alert) -> None:
        key = (alert.issue_type, frozenset(d for d in alert.drugs_involved.split(";") if d))
        existing = dedup.get(key)
        if existing is None or SEVERITY_RANK.get(alert.severity, 0) > SEVERITY_RANK.get(existing.severity, 0):
            dedup[key] = alert

    # 1. Drug-drug interactions
    for a, b in combinations(sorted(all_generics), 2):
        ix = ref.interactions.get((a, b))
        if ix is not None:
            conf = round(min(entry_conf_by_drug.get(a, 0.9), entry_conf_by_drug.get(b, 0.9)), 2)
            _add_alert(
                H4Alert(
                    patient_id=patient_id,
                    issue_type="interaction",
                    severity=ix.severity,
                    drugs_involved=f"{a};{b}",
                    suggested_action=ix.recommended_action or f"Review interaction between {a} and {b}.",
                    confidence=conf,
                )
            )

    # 2a. Duplicate therapy — same generic in >=2 separate entries
    for g, cnt in sorted(entry_count_by_drug.items()):
        if cnt >= 2:
            drug_info = ref.drugs.get(g)
            dg_id = drug_info.duplicate_group if drug_info else ""
            group = ref.duplicate_groups.get(dg_id) if dg_id else None
            severity = "major" if g == "paracetamol" else (group.severity if group else "moderate")
            action = (
                group.recommended_action
                if group and group.recommended_action
                else f"Eliminate duplicate {g} entry and confirm total daily dose."
            )
            _add_alert(
                H4Alert(
                    patient_id=patient_id,
                    issue_type="duplicate_therapy",
                    severity=severity,
                    drugs_involved=g,
                    suggested_action=action,
                    confidence=round(entry_conf_by_drug.get(g, 0.9), 2),
                )
            )

    # 2b. Duplicate therapy — same duplicate_group across different entries
    for i in range(len(active_entries)):
        for j in range(i + 1, len(active_entries)):
            for g1 in active_entries[i].generics:
                d1 = ref.drugs.get(g1)
                if not d1 or not d1.duplicate_group:
                    continue
                for g2 in active_entries[j].generics:
                    if g1 == g2:
                        continue
                    d2 = ref.drugs.get(g2)
                    if not d2 or d2.duplicate_group != d1.duplicate_group:
                        continue
                    group = ref.duplicate_groups.get(d1.duplicate_group)
                    severity = group.severity if group else "moderate"
                    action = (
                        group.recommended_action
                        if group and group.recommended_action
                        else f"Review duplicate therapy in group {d1.duplicate_group} ({g1}; {g2})."
                    )
                    a_s, b_s = sorted((g1, g2))
                    conf = round(min(active_entries[i].confidence, active_entries[j].confidence), 2)
                    _add_alert(
                        H4Alert(
                            patient_id=patient_id,
                            issue_type="duplicate_therapy",
                            severity=severity,
                            drugs_involved=f"{a_s};{b_s}",
                            suggested_action=action,
                            confidence=conf,
                        )
                    )

    # 3. Renal dose (strictly < egfr_below; lowest applicable threshold wins)
    if egfr is not None:
        for g in sorted(all_generics):
            rules = ref.renal_rules.get(g, [])
            applicable = [r for r in rules if egfr < r.egfr_below]
            if applicable:
                best = applicable[0]  # sorted ascending by egfr_below -> lowest threshold
                _add_alert(
                    H4Alert(
                        patient_id=patient_id,
                        issue_type="renal_dose",
                        severity=best.severity,
                        drugs_involved=g,
                        suggested_action=best.recommended_action
                        or f"Adjust or avoid {g} for eGFR {egfr:.0f} (< {best.egfr_below}).",
                        confidence=round(entry_conf_by_drug.get(g, 0.9), 2),
                    )
                )

    # 4. Contraindications (condition, allergy, pregnancy; at most one per drug at highest severity)
    for g in sorted(all_generics):
        best_sev: str | None = None
        best_action: str = ""

        def _consider(sev: str, act: str) -> None:
            nonlocal best_sev, best_action
            if best_sev is None or SEVERITY_RANK.get(sev, 0) > SEVERITY_RANK.get(best_sev, 0):
                best_sev = sev
                best_action = act

        for ci in ref.contraindications.get(g, []):
            if ci.condition_id in active_conditions:
                _consider(ci.severity, ci.recommended_action or f"Avoid {g} in {ci.condition_name}.")

        if is_pregnant:
            drug_info = ref.drugs.get(g)
            if drug_info is not None:
                if drug_info.pregnancy_category == "X":
                    _consider("contraindicated", f"Avoid {g} in pregnancy (Category X teratogen risk).")
                elif drug_info.pregnancy_category == "D":
                    _consider("major", f"Avoid {g} in pregnancy if safer alternative exists (Category D).")

        if best_sev is not None:
            _add_alert(
                H4Alert(
                    patient_id=patient_id,
                    issue_type="contraindication",
                    severity=best_sev,
                    drugs_involved=g,
                    suggested_action=best_action,
                    confidence=round(entry_conf_by_drug.get(g, 0.9), 2),
                )
            )

    alerts = [
        a for a in dedup.values()
        if not (suppress_minor and a.severity == "minor")
    ]
    alerts.sort(key=lambda a: (-SEVERITY_RANK.get(a.severity, 0), a.issue_type, a.drugs_involved))
    return alerts
