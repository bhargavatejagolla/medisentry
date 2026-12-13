from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from .context import extract_active_conditions
from .reference import load_h4_reference
from .resolver import H4MedicationResolver
from .safety import evaluate_patient_h4


def _parse_egfr(raw: Any) -> float | None:
    text = str(raw or "").strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def run_h4_pipeline(
    data_dir: Path,
    *,
    split: str,
    out_dir: Path,
) -> dict[str, Any]:
    """Run the complete H4 pipeline on train or test patients and write submission CSVs."""
    ref = load_h4_reference(data_dir)
    resolver = H4MedicationResolver(ref)
    patients = pd.read_csv(data_dir / f"patients_{split}.csv", keep_default_na=False)

    res_rows: list[dict[str, str]] = []
    pred_rows: list[dict[str, Any]] = []

    for row in patients.itertuples(index=False):
        pid = str(row.patient_id).strip()
        egfr = _parse_egfr(row.egfr_ml_min_1_73m2)
        is_pregnant = str(row.pregnant).strip().upper() == "Y"
        active_conditions = extract_active_conditions(
            str(row.diagnoses),
            str(row.allergies),
            str(row.pregnant),
            ref,
        )

        entries = [
            resolver.resolve_entry(tok)
            for tok in resolver.split_entries(str(row.medication_list))
        ]
        for entry in entries:
            res_rows.append(
                {
                    "patient_id": pid,
                    "written_token": entry.written_token,
                    "resolved_generic": ";".join(entry.generics),
                }
            )

        alerts = evaluate_patient_h4(
            patient_id=pid,
            entries=entries,
            egfr=egfr,
            is_pregnant=is_pregnant,
            active_conditions=active_conditions,
            ref=ref,
        )
        for alert in alerts:
            pred_rows.append(
                {
                    "patient_id": alert.patient_id,
                    "issue_type": alert.issue_type,
                    "severity": alert.severity,
                    "drugs_involved": alert.drugs_involved,
                    "suggested_action": alert.suggested_action,
                    "confidence": alert.confidence,
                }
            )

    out_dir.mkdir(parents=True, exist_ok=True)
    pred_cols = ["patient_id", "issue_type", "severity", "drugs_involved", "suggested_action", "confidence"]
    res_cols = ["patient_id", "written_token", "resolved_generic"]
    pd.DataFrame(pred_rows, columns=pred_cols).to_csv(out_dir / "H4_predictions.csv", index=False)
    pd.DataFrame(res_rows, columns=res_cols).to_csv(out_dir / "H4_resolution.csv", index=False)

    return {
        "split": split,
        "patients": len(patients),
        "entries": len(res_rows),
        "resolved_entries": sum(1 for r in res_rows if r["resolved_generic"]),
        "alerts": len(pred_rows),
        "out_dir": str(out_dir),
    }
