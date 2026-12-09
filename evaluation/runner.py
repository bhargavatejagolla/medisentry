"""Runs the engine against sample patients and reports a scoreboard."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.domain.enums import Severity  # noqa: E402
from app.domain.reference import load_reference  # noqa: E402
from app.domain.schemas import Patient  # noqa: E402
from app.engine.pipeline import run_assessment  # noqa: E402

from .metrics import CaseResult, compute  # noqa: E402


def run() -> dict[str, Any]:
    ref = load_reference(ROOT / "backend" / "data" / "reference")
    samples = ROOT / "backend" / "data" / "samples"

    results: list[CaseResult] = []
    for path in sorted(samples.glob("*.json")):
        patient_data = json.loads(path.read_text(encoding="utf-8"))
        patient = Patient(**patient_data)
        resp = run_assessment(patient, ref)

        predicted_keys: set[tuple[str, tuple[str, ...]]] = {
            (alert.issue_type.value, tuple(sorted(alert.med_ids)))
            for alert in resp.alerts
        }

        low = sum(
            1
            for a in resp.alerts
            if a.severity in (Severity.LOW, Severity.REVIEW_RECOMMENDED)
        )
        high = sum(1 for a in resp.alerts if a.severity == Severity.HIGH)

        results.append(
            CaseResult(
                patient_id=str(patient.id),
                expected_issue_keys=set(),
                predicted_issue_keys=predicted_keys,
                low_severity_alerts=low,
                high_severity_alerts=high,
            )
        )

        print(f"\n=== {path.name} ===")
        print(f"  medications: {resp.summary.total_medications}")
        print(f"  alerts: {resp.summary.total_alerts}")
        print(f"    high: {resp.summary.high}")
        print(f"    moderate: {resp.summary.moderate}")
        print(f"    low+review: {resp.summary.low + resp.summary.review_recommended}")
        print(f"  unresolved: {resp.summary.unresolved_medications}")
        for a in resp.alerts[:5]:
            print(
                f"    [{a.severity.value}] {a.issue_type.value}: "
                f"{', '.join(a.med_names)}"
            )

    metrics = compute(results)
    print("\n=== SCOREBOARD ===")
    for k, v in metrics.items():
        print(f"  {k}: {v}")

    out = ROOT / "evaluation" / "metrics.json"
    out.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print(f"\nWritten: {out}")
    return metrics


if __name__ == "__main__":
    run()
