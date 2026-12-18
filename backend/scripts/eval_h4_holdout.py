"""Repeated patient-grouped holdout evaluation for the complete HC-04 pipeline.

Runs 5 independent 80/20 GroupShuffleSplit evaluations (1,200 dev / 300 unseen holdout
patients per seed), fitting all ML & Platt calibration steps ONLY on the 1,200 dev patients
and scoring the 300 held-out patients via the official evaluate.py script.
Reports mean, standard deviation, min (worst-case), and max across all seeds.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold, GroupShuffleSplit

BACKEND_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import app.h4.ml_resolver as ml_mod  # noqa: E402
import app.h4.resolver as res_mod  # noqa: E402
from app.h4.context import extract_active_conditions  # noqa: E402
from app.h4.ml_resolver import H4MLResolver  # noqa: E402
from app.h4.reference import load_h4_reference  # noqa: E402
from app.h4.resolver import H4MedicationResolver  # noqa: E402
from app.h4.safety import evaluate_patient_h4  # noqa: E402
from scripts.train_h4_ml import (  # noqa: E402
    _build_feature_text,
    _build_reference_augments,
    _extract_top1_margin,
    _make_drug_pipe,
    _make_non_drug_pipe,
)

DATA_DIR = ROOT_DIR / "dataset" / "new" / "H4_Medication_Safety_Checker" / "data"
EVALUATOR_PY = ROOT_DIR / "dataset" / "new" / "H4_Medication_Safety_Checker" / "evaluate.py"
OUT_SUMMARY = ROOT_DIR / "reports" / "h4_repeated_holdout_summary.json"


def _parse_egfr(raw: str) -> float | None:
    s = str(raw or "").strip()
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _run_single_seed(
    seed: int,
    df_p: pd.DataFrame,
    df_res: pd.DataFrame,
    df_lbl: pd.DataFrame,
    aug_texts: list[str],
    aug_labels: list[str],
) -> dict[str, float | int]:
    gss = GroupShuffleSplit(n_splits=1, test_size=0.20, random_state=seed)
    dev_idx, hold_idx = next(gss.split(df_res, df_res["target"], groups=df_res["patient_id"]))
    dev_pids = set(df_res.iloc[dev_idx]["patient_id"])
    hold_pids = set(df_res.iloc[hold_idx]["patient_id"])
    assert dev_pids.isdisjoint(hold_pids)
    assert len(dev_pids) == 1200 and len(hold_pids) == 300

    dev_df = df_res[df_res["patient_id"].isin(dev_pids)].reset_index(drop=True)

    gkf = GroupKFold(n_splits=5)
    oof_margins = np.zeros((len(dev_df), 2), dtype=float)
    oof_preds = [""] * len(dev_df)
    for tr_i, va_i in gkf.split(dev_df, dev_df["target"], groups=dev_df["patient_id"]):
        tr_sub = dev_df.iloc[tr_i]
        va_sub = dev_df.iloc[va_i]
        assert set(tr_sub["patient_id"]).isdisjoint(set(va_sub["patient_id"]))
        tr_drugs = tr_sub[tr_sub["is_non_drug"] == 0]
        dp = _make_drug_pipe(2.0).fit(
            tr_drugs["feat"].tolist() + aug_texts,
            tr_drugs["target"].tolist() + aug_labels,
        )
        preds_va, x_m = _extract_top1_margin(dp, va_sub["feat"].tolist())
        oof_margins[va_i] = x_m
        for pos, row_i in enumerate(va_i):
            oof_preds[row_i] = preds_va[pos]

    dev_drug_mask = (dev_df["is_non_drug"] == 0).values
    dev_correct = np.array([1 if oof_preds[i] == dev_df["target"].iloc[i] else 0 for i in range(len(dev_df))])
    platt = LogisticRegression(C=1.0, max_iter=200).fit(oof_margins[dev_drug_mask], dev_correct[dev_drug_mask])

    dev_nd = _make_non_drug_pipe(2.0).fit(dev_df["feat"].tolist(), dev_df["is_non_drug"].values)
    dev_drugs_all = dev_df[dev_df["is_non_drug"] == 0]
    dev_dp = _make_drug_pipe(2.0).fit(
        dev_drugs_all["feat"].tolist() + aug_texts,
        dev_drugs_all["target"].tolist() + aug_labels,
    )

    dev_ml = H4MLResolver({
        "non_drug_pipe": dev_nd,
        "drug_pipe": dev_dp,
        "platt_calibrator": platt,
        "non_drug_threshold": 0.6,
        "drug_threshold": 0.45,
    })

    orig_loader = ml_mod.load_h4_ml_resolver
    orig_res_loader = res_mod.load_h4_ml_resolver
    ml_mod.load_h4_ml_resolver = lambda artifact_path=None: dev_ml  # type: ignore[assignment]
    res_mod.load_h4_ml_resolver = lambda artifact_path=None: dev_ml  # type: ignore[assignment]

    try:
        ref = load_h4_reference(DATA_DIR)
        resolver = H4MedicationResolver(ref)
        hold_patients = df_p[df_p["patient_id"].isin(hold_pids)]

        pred_rows: list[dict[str, object]] = []
        res_rows: list[dict[str, str]] = []
        for row in hold_patients.itertuples(index=False):
            pid = str(row.patient_id).strip()
            entries = resolver.split_entries(str(row.medication_list))
            resolved_entries = [resolver.resolve_entry(e) for e in entries]
            for re_item in resolved_entries:
                res_rows.append({
                    "patient_id": pid,
                    "written_token": re_item.written_token,
                    "resolved_generic": ";".join(re_item.generics),
                })
            egfr = _parse_egfr(str(row.egfr_ml_min_1_73m2))
            is_pregnant = str(row.pregnant).strip().upper() == "Y"
            active_conds = extract_active_conditions(str(row.diagnoses), str(row.allergies), str(row.pregnant), ref)
            alerts = evaluate_patient_h4(
                patient_id=pid,
                entries=resolved_entries,
                egfr=egfr,
                is_pregnant=is_pregnant,
                active_conditions=active_conds,
                ref=ref,
            )
            for a in alerts:
                pred_rows.append({
                    "patient_id": a.patient_id,
                    "issue_type": a.issue_type,
                    "severity": a.severity,
                    "drugs_involved": a.drugs_involved,
                    "suggested_action": a.suggested_action,
                    "confidence": a.confidence,
                })
    finally:
        ml_mod.load_h4_ml_resolver = orig_loader
        res_mod.load_h4_ml_resolver = orig_res_loader

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        sub_pred = tmp_dir / "holdout_predictions.csv"
        sub_res = tmp_dir / "holdout_resolution.csv"
        truth_lbl = tmp_dir / "holdout_labels.csv"
        truth_res = tmp_dir / "holdout_truth_resolution.csv"
        out_score = tmp_dir / "score.json"

        pd.DataFrame(pred_rows, columns=["patient_id", "issue_type", "severity", "drugs_involved", "suggested_action", "confidence"]).to_csv(sub_pred, index=False)
        pd.DataFrame(res_rows, columns=["patient_id", "written_token", "resolved_generic"]).to_csv(sub_res, index=False)
        df_lbl[df_lbl["patient_id"].isin(hold_pids)].to_csv(truth_lbl, index=False)
        df_res[df_res["patient_id"].isin(hold_pids)][["patient_id", "written_token", "resolved_generic"]].to_csv(truth_res, index=False)

        subprocess.run(
            [
                sys.executable,
                str(EVALUATOR_PY),
                "--submission", str(sub_pred),
                "--submission-resolution", str(sub_res),
                "--truth", str(truth_lbl),
                "--truth-resolution", str(truth_res),
                "--out", str(out_score),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        score_data = json.loads(out_score.read_text(encoding="utf-8"))

    comp = score_data["components"]
    near_misses_total = int((df_lbl["patient_id"].isin(hold_pids) & (df_lbl["near_miss"] == "1")).sum())
    return {
        "seed": seed,
        "holdout_patients": 300,
        "near_misses_in_split": near_misses_total,
        "primary_score": float(score_data["primary_score"]),
        "resolution_accuracy": float(comp["resolution_accuracy"]),
        "serious_recall": float(comp["serious_recall"]),
        "near_miss_recall": float(comp["near_miss_serious_recall"]),
        "precision_all": float(comp["precision_all"]),
        "graded_recall": float(comp["graded_recall_non_minor"]),
        "alert_fatigue_multiplier": float(comp["alert_fatigue_multiplier"]),
        "noise_per_patient": float(comp["noise_alerts_per_patient"]),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seeds", type=int, nargs="+", default=[42, 7, 2026, 99, 123])
    args = parser.parse_args()

    df_p = pd.read_csv(DATA_DIR / "patients_train.csv", dtype=str, keep_default_na=False)
    df_res = pd.read_csv(DATA_DIR / "train_resolution.csv", dtype=str, keep_default_na=False)
    df_lbl = pd.read_csv(DATA_DIR / "train_labels.csv", dtype=str, keep_default_na=False)

    df_res["target"] = df_res["resolved_generic"].apply(
        lambda s: ";".join(sorted(x.strip().lower() for x in s.split(";") if x.strip()))
    )
    df_res["is_non_drug"] = (df_res["target"] == "").astype(int)
    df_res["feat"] = df_res["written_token"].apply(_build_feature_text)
    aug_texts, aug_labels = _build_reference_augments(DATA_DIR)

    per_seed = []
    for seed in args.seeds:
        res = _run_single_seed(seed, df_p, df_res, df_lbl, aug_texts, aug_labels)
        per_seed.append(res)
        print(
            f"Seed {seed:4d} | Primary={res['primary_score']:.4f} "
            f"Res={res['resolution_accuracy']:.4f} Serious={res['serious_recall']:.4f} "
            f"NearMiss={res['near_miss_recall']:.4f} ({res['near_misses_in_split']} cases) "
            f"Prec={res['precision_all']:.4f}"
        )

    metric_keys = [
        "primary_score",
        "resolution_accuracy",
        "serious_recall",
        "near_miss_recall",
        "precision_all",
        "graded_recall",
        "alert_fatigue_multiplier",
        "noise_per_patient",
    ]
    aggregate = {}
    for k in metric_keys:
        vals = [float(r[k]) for r in per_seed]
        aggregate[k] = {
            "mean": round(statistics.mean(vals), 4),
            "std": round(statistics.pstdev(vals) if len(vals) > 1 else 0.0, 4),
            "min": round(min(vals), 4),
            "max": round(max(vals), 4),
        }

    summary = {"seeds": args.seeds, "per_seed": per_seed, "aggregate": aggregate}
    OUT_SUMMARY.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print("\nAggregate across seeds:", json.dumps(aggregate, indent=2))
    print("Saved:", OUT_SUMMARY)


if __name__ == "__main__":
    main()
