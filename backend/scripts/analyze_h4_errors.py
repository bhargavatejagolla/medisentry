"""Deep 5-seed patient-grouped clinical error analysis for the HC-04 pipeline.

Runs the exact same 5-seed GroupShuffleSplit (1,200 dev / 300 holdout patients)
as eval_h4_holdout.py, categorizing every false negative, near-miss miss,
severity mismatch, false positive, and medication resolution error.
"""
from __future__ import annotations

from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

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
OUT_JSON = ROOT_DIR / "reports" / "h4_error_analysis_5seed.json"
SEEDS = [42, 7, 2026, 99, 123]


def _norm_set(s: str) -> frozenset[str]:
    return frozenset(x.strip().lower() for x in str(s or "").split(";") if x.strip())


def _parse_egfr(raw: str) -> float | None:
    s = str(raw or "").strip()
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def main() -> None:
    ref = load_h4_reference(DATA_DIR)
    df_p = pd.read_csv(DATA_DIR / "patients_train.csv", dtype=str, keep_default_na=False)
    df_res = pd.read_csv(DATA_DIR / "train_resolution.csv", dtype=str, keep_default_na=False)
    df_lbl = pd.read_csv(DATA_DIR / "train_labels.csv", dtype=str, keep_default_na=False)

    df_p["pid_norm"] = df_p["patient_id"].str.strip().str.upper()
    df_res["pid_norm"] = df_res["patient_id"].str.strip().str.upper()
    df_lbl["pid_norm"] = df_lbl["patient_id"].str.strip().str.upper()

    p_map = {r["pid_norm"]: r for _, r in df_p.iterrows()}

    df_res["target"] = df_res["resolved_generic"].fillna("").astype(str).str.strip().str.lower()
    df_res["is_non_drug"] = (df_res["target"] == "").astype(int)
    df_res["feat"] = df_res["written_token"].map(_build_feature_text)
    aug_texts, aug_labels = _build_reference_augments(DATA_DIR)

    fn_by_type: Counter[str] = Counter()
    fn_by_cause: Counter[str] = Counter()
    fp_by_type: Counter[str] = Counter()
    fp_by_cause: Counter[str] = Counter()
    sev_mismatch_counts: Counter[str] = Counter()
    res_err_by_method: Counter[str] = Counter()
    res_total_by_method: Counter[str] = Counter()

    near_miss_misses: list[dict[str, object]] = []
    fn_examples: list[dict[str, object]] = []
    fp_examples: list[dict[str, object]] = []
    res_examples: list[dict[str, object]] = []
    sev_examples: list[dict[str, object]] = []

    per_seed_summary: list[dict[str, object]] = []

    for seed in SEEDS:
        gss = GroupShuffleSplit(n_splits=1, test_size=0.20, random_state=seed)
        dev_idx, hold_idx = next(gss.split(df_res, df_res["target"], groups=df_res["patient_id"]))
        dev_pids = set(df_res.iloc[dev_idx]["patient_id"])
        hold_pids = set(df_res.iloc[hold_idx]["patient_id"])
        hold_pids_norm = {p.strip().upper() for p in hold_pids}

        dev_df = df_res[df_res["patient_id"].isin(dev_pids)].reset_index(drop=True)
        gkf = GroupKFold(n_splits=5)
        oof_margins = np.zeros((len(dev_df), 2), dtype=float)
        oof_preds = [""] * len(dev_df)
        for tr_i, va_i in gkf.split(dev_df, dev_df["target"], groups=dev_df["patient_id"]):
            tr_sub = dev_df.iloc[tr_i]
            va_sub = dev_df.iloc[va_i]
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
            resolver = H4MedicationResolver(ref)
            hold_patients = df_p[df_p["pid_norm"].isin(hold_pids_norm)]

            pred_by_pid: dict[str, dict[tuple[str, frozenset[str]], object]] = defaultdict(dict)
            res_by_pid_tok: dict[tuple[str, str], object] = {}
            active_gens_by_pid: dict[str, set[str]] = {}
            stopped_gens_by_pid: dict[str, set[str]] = {}
            conds_by_pid: dict[str, set[str]] = {}

            for row in hold_patients.itertuples(index=False):
                pid = str(row.pid_norm)
                entries = resolver.split_entries(str(row.medication_list))
                resolved_entries = [resolver.resolve_entry(e) for e in entries]
                for re_item in resolved_entries:
                    res_by_pid_tok[(pid, re_item.written_token.strip().lower())] = re_item
                    res_total_by_method[re_item.method] += 1
                active_gens_by_pid[pid] = {g for e in resolved_entries if not e.is_stopped for g in e.generics}
                stopped_gens_by_pid[pid] = {g for e in resolved_entries if e.is_stopped for g in e.generics}
                egfr = _parse_egfr(str(row.egfr_ml_min_1_73m2))
                is_pregnant = str(row.pregnant).strip().upper() == "Y"
                active_conds = extract_active_conditions(str(row.diagnoses), str(row.allergies), str(row.pregnant), ref)
                conds_by_pid[pid] = active_conds
                alerts = evaluate_patient_h4(
                    patient_id=pid,
                    entries=resolved_entries,
                    egfr=egfr,
                    is_pregnant=is_pregnant,
                    active_conditions=active_conds,
                    ref=ref,
                )
                for a in alerts:
                    pred_by_pid[pid][(a.issue_type, _norm_set(a.drugs_involved))] = a

            # Resolution errors
            hold_res = df_res[df_res["pid_norm"].isin(hold_pids_norm)]
            seed_res_err = 0
            for r in hold_res.itertuples(index=False):
                key = (r.pid_norm, str(r.written_token).strip().lower())
                re_item = res_by_pid_tok.get(key)
                gold_set = _norm_set(r.target)
                pred_set = frozenset(re_item.generics) if re_item else frozenset()
                if pred_set != gold_set:
                    seed_res_err += 1
                    meth = re_item.method if re_item else "missing"
                    res_err_by_method[meth] += 1
                    if len(res_examples) < 40:
                        res_examples.append({
                            "seed": seed,
                            "patient_id": r.pid_norm,
                            "written_token": r.written_token,
                            "gold": sorted(gold_set),
                            "pred": sorted(pred_set),
                            "method": meth,
                            "confidence": re_item.confidence if re_item else 0.0,
                        })

            # Label comparison
            hold_lbl = df_lbl[df_lbl["pid_norm"].isin(hold_pids_norm)]
            gold_keys_by_pid: dict[str, dict[tuple[str, frozenset[str]], dict[str, str]]] = defaultdict(dict)
            seed_fn = 0
            seed_nm_total = 0
            seed_nm_miss = 0
            for r in hold_lbl.itertuples(index=False):
                pid = r.pid_norm
                itype = str(r.issue_type).strip().lower()
                sev = str(r.severity).strip().lower()
                dset = _norm_set(r.drugs_involved)
                nm = str(r.near_miss).strip().lower() in ("1", "true", "y", "yes")
                gold_keys_by_pid[pid][(itype, dset)] = {"severity": sev, "near_miss": str(nm)}
                if nm:
                    seed_nm_total += 1
                pred_a = pred_by_pid[pid].get((itype, dset))
                if pred_a is None:
                    seed_fn += 1
                    fn_by_type[itype] += 1
                    p_row = p_map[pid]
                    act_g = active_gens_by_pid.get(pid, set())
                    stop_g = stopped_gens_by_pid.get(pid, set())
                    missing_drugs = sorted(d for d in dset if d not in act_g)
                    if missing_drugs:
                        if any(d in stop_g for d in missing_drugs):
                            cause = "stopped_marker_false_positive"
                        else:
                            cause = "medication_resolution_failure"
                    elif itype == "contraindication":
                        cause = "condition_or_allergy_extraction_or_rule_gap"
                    elif itype == "renal_dose":
                        cause = "renal_rule_or_egfr_gap"
                    elif sev == "minor":
                        cause = "minor_intentionally_suppressed"
                    else:
                        cause = "clinical_rule_gap"
                    fn_by_cause[cause] += 1
                    info = {
                        "seed": seed,
                        "patient_id": pid,
                        "issue_type": itype,
                        "gold_severity": sev,
                        "near_miss": nm,
                        "drugs_involved": sorted(dset),
                        "cause": cause,
                        "missing_drugs": missing_drugs,
                        "diagnoses": p_row["diagnoses"],
                        "allergies": p_row["allergies"],
                        "pregnant": p_row["pregnant"],
                        "egfr": p_row["egfr_ml_min_1_73m2"],
                        "med_list": p_row["medication_list"],
                        "extracted_conditions": sorted(conds_by_pid.get(pid, set())),
                    }
                    if nm:
                        seed_nm_miss += 1
                        near_miss_misses.append(info)
                    elif sev in ("contraindicated", "major") and len(fn_examples) < 35:
                        fn_examples.append(info)
                else:
                    if sev != "minor" and pred_a.severity != sev:
                        sev_mismatch_counts[f"{itype}:{sev}->{pred_a.severity}"] += 1
                        if len(sev_examples) < 25:
                            sev_examples.append({
                                "seed": seed,
                                "patient_id": pid,
                                "issue_type": itype,
                                "drugs": sorted(dset),
                                "gold_severity": sev,
                                "pred_severity": pred_a.severity,
                            })

            # False positives
            seed_fp = 0
            for pid, pdict in pred_by_pid.items():
                for (itype, dset), a in pdict.items():
                    if (itype, dset) not in gold_keys_by_pid[pid]:
                        seed_fp += 1
                        fp_by_type[itype] += 1
                        p_row = p_map[pid]
                        if itype == "contraindication":
                            cause = "false_condition_or_allergy_match"
                        elif itype == "duplicate_therapy":
                            cause = "duplicate_rule_or_stopped_or_res_error"
                        else:
                            cause = "resolution_or_rule_mismatch"
                        fp_by_cause[cause] += 1
                        if len(fp_examples) < 30:
                            fp_examples.append({
                                "seed": seed,
                                "patient_id": pid,
                                "issue_type": itype,
                                "pred_severity": a.severity,
                                "drugs": sorted(dset),
                                "cause": cause,
                                "diagnoses": p_row["diagnoses"],
                                "allergies": p_row["allergies"],
                                "med_list": p_row["medication_list"],
                                "extracted_conditions": sorted(conds_by_pid.get(pid, set())),
                            })

            per_seed_summary.append({
                "seed": seed,
                "resolution_errors": seed_res_err,
                "false_negatives": seed_fn,
                "false_positives": seed_fp,
                "near_miss_total": seed_nm_total,
                "near_miss_missed": seed_nm_miss,
            })
        finally:
            ml_mod.load_h4_ml_resolver = orig_loader
            res_mod.load_h4_ml_resolver = orig_res_loader

    report = {
        "seeds": SEEDS,
        "per_seed": per_seed_summary,
        "fn_by_type": dict(fn_by_type),
        "fn_by_cause": dict(fn_by_cause),
        "fp_by_type": dict(fp_by_type),
        "fp_by_cause": dict(fp_by_cause),
        "severity_mismatches": dict(sev_mismatch_counts),
        "resolution_total_by_method": dict(res_total_by_method),
        "resolution_errors_by_method": dict(res_err_by_method),
        "near_miss_misses": near_miss_misses,
        "serious_fn_examples": fn_examples,
        "fp_examples": fp_examples,
        "resolution_error_examples": res_examples,
        "severity_mismatch_examples": sev_examples,
    }
    OUT_JSON.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({
        "per_seed": per_seed_summary,
        "fn_by_type": dict(fn_by_type),
        "fn_by_cause": dict(fn_by_cause),
        "fp_by_type": dict(fp_by_type),
        "severity_mismatches": dict(sev_mismatch_counts),
        "resolution_errors_by_method": dict(res_err_by_method),
        "near_miss_misses_count": len(near_miss_misses),
    }, indent=2))


if __name__ == "__main__":
    main()
