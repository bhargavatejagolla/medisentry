"""Evaluation metrics — mirrors the spirit of evaluate.py.

Once real HC-04 evaluate.py arrives, we swap this for the actual scorer.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class CaseResult:
    patient_id: str
    expected_issue_keys: set[tuple[str, tuple[str, ...]]]
    predicted_issue_keys: set[tuple[str, tuple[str, ...]]]
    low_severity_alerts: int
    high_severity_alerts: int


def compute(results: list[CaseResult]) -> dict[str, Any]:
    total_expected = sum(len(r.expected_issue_keys) for r in results)
    total_hit = sum(len(r.expected_issue_keys & r.predicted_issue_keys) for r in results)
    total_pred = sum(len(r.predicted_issue_keys) for r in results)

    recall = total_hit / total_expected if total_expected else 0.0
    precision = total_hit / total_pred if total_pred else 0.0
    low_per_patient = (
        sum(r.low_severity_alerts for r in results) / len(results) if results else 0.0
    )

    return {
        "cases": len(results),
        "expected_total": total_expected,
        "predicted_total": total_pred,
        "true_positives": total_hit,
        "serious_recall": round(recall, 4),
        "precision": round(precision, 4),
        "low_severity_alerts_per_patient": round(low_per_patient, 3),
    }
