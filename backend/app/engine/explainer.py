"""Alert explainability.

Pure Python by default: deterministic template works with zero external services.
Optional prose_formatter callback may be injected from intelligence/ (e.g. Groq),
preserving 100% engine purity (zero Groq/FastAPI/DB imports here).
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ..domain.schemas import Alert

ProseFormatter = Callable[[dict[str, Any], list[str]], str]


def _template(alert: Alert) -> tuple[str, dict[str, Any]]:
    title = f"{alert.severity.value.title()} potential {alert.issue_type.value}"
    reasoning: dict[str, Any] = {
        "detected": (
            f"Rule {alert.rule_id} matched medications: "
            f"{', '.join(alert.med_names)}"
        ),
        "why_it_matters": f"Reference severity: {alert.severity.value}",
        "patient_context": alert.patient_context_used,
        "confidence": (
            f"Medication identities resolved at confidence "
            f"{', '.join(f'{c:.2f}' for c in alert.match_confidences)}"
        ),
        "suggested_action": alert.suggested_action,
        "limitations": alert.limitations,
        "disclaimer": "Decision support only. A clinician decides.",
    }
    return title, reasoning


def explain(
    alert: Alert,
    prose_formatter: ProseFormatter | None = None,
) -> Alert:
    """Populate alert.title and alert.reasoning. Never throws."""
    title, reasoning = _template(alert)
    alert.title = title
    alert.reasoning = reasoning

    if prose_formatter is not None:
        try:
            prose = prose_formatter(reasoning, alert.med_names)
            if prose:
                alert.reasoning["formatted_prose"] = prose
        except Exception:
            # Fail silently, keep deterministic template
            pass

    return alert
