"""Alert prioritization and de-duplication.

HARD RULE: serious alerts are NEVER hidden by the budget.
Only low / review_recommended are grouped.
"""
from __future__ import annotations

from ..domain.enums import Severity
from ..domain.schemas import Alert, Patient

# Display ranking weights (NOT clinical severity)
SEVERITY_WEIGHT = {
    Severity.HIGH: 1.0,
    Severity.MODERATE: 0.6,
    Severity.LOW: 0.25,
    Severity.REVIEW_RECOMMENDED: 0.2,
    Severity.INFO: 0.1,
}

# Alerts at these severities are ALWAYS surfaced regardless of budget
ALWAYS_SHOW = {Severity.HIGH, Severity.MODERATE}


def _context_factor(alert: Alert, patient: Patient) -> float:
    factor = 1.0
    if (
        alert.issue_type.value == "renal"
        and patient.egfr is not None
        and patient.egfr < 45
    ):
        factor += 0.15
    if alert.issue_type.value == "contraindication" and patient.pregnant:
        factor += 0.2
    return factor


def _score(alert: Alert, patient: Patient) -> float:
    base = SEVERITY_WEIGHT.get(alert.severity, 0.1)
    min_conf = min(alert.match_confidences) if alert.match_confidences else 0.5
    return round(base * (0.5 + 0.5 * min_conf) * _context_factor(alert, patient), 4)


def prioritize(
    alerts: list[Alert], patient: Patient, budget: int = 15
) -> list[Alert]:
    # De-dupe by (rule_id, sorted(med_ids)) keeping highest severity
    seen: dict[tuple[str, tuple[str, ...]], Alert] = {}
    for a in alerts:
        key = (a.rule_id, tuple(sorted(a.med_ids)))
        existing = seen.get(key)
        if existing is None or (
            SEVERITY_WEIGHT.get(a.severity, 0)
            > SEVERITY_WEIGHT.get(existing.severity, 0)
        ):
            seen[key] = a

    unique = list(seen.values())
    for a in unique:
        a.score = _score(a, patient)

    unique.sort(
        key=lambda x: (x.score, SEVERITY_WEIGHT.get(x.severity, 0)), reverse=True
    )

    # Budget: keep all ALWAYS_SHOW + fill remaining with highest-scored others
    priority = [a for a in unique if a.severity in ALWAYS_SHOW]
    others = [a for a in unique if a.severity not in ALWAYS_SHOW]

    remaining = max(0, budget - len(priority))
    return priority + others[:remaining]
