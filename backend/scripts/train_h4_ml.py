"""Train, calibrate, and validate the HC-04 ML Medication Resolver.

1. Splits patients into 80% dev / 20% independent patient-grouped holdout (GroupShuffleSplit).
2. Runs 5-fold GroupKFold CV on the 80% dev split to tune C & nd_thresh and fit
   a Platt confidence calibrator (LogisticRegression on [top1_score, margin]).
3. Evaluates unbiased accuracy, ECE, and Brier score on the 20% unseen holdout.
4. Refits the final model + Platt calibrator on 100% of train_resolution (+ reference augments)
   and freezes h4_ml_resolver.joblib + model_metadata.json.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys

import joblib
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss
from sklearn.model_selection import GroupKFold, GroupShuffleSplit
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.svm import LinearSVC

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.h4.ml_resolver import H4MLResolver, normalize_for_ml  # noqa: E402
from app.h4.reference import load_h4_reference  # noqa: E402

DATA_DIR = BACKEND_DIR.parent / "dataset" / "new" / "H4_Medication_Safety_Checker" / "data"
ARTIFACT_PATH = BACKEND_DIR / "app" / "h4" / "artifacts" / "h4_ml_resolver.joblib"
METADATA_PATH = BACKEND_DIR / "app" / "h4" / "artifacts" / "model_metadata.json"


def _build_feature_text(token: str) -> str:
    raw = " ".join(token.strip().lower().split())
    clean = normalize_for_ml(token)
    return f"{clean} | {raw}"


def _make_non_drug_pipe(c_val: float = 2.0) -> Pipeline:
    return Pipeline([
        ("vec", FeatureUnion([
            ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=1, sublinear_tf=True)),
            ("word", TfidfVectorizer(analyzer="word", ngram_range=(1, 2), min_df=1, sublinear_tf=True)),
        ])),
        ("clf", LogisticRegression(C=c_val, max_iter=300, tol=1e-3, class_weight="balanced")),
    ])


def _make_drug_pipe(c_val: float = 2.0) -> Pipeline:
    return Pipeline([
        ("vec", FeatureUnion([
            ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=1, sublinear_tf=True)),
            ("word", TfidfVectorizer(analyzer="word", ngram_range=(1, 2), min_df=1, sublinear_tf=True)),
        ])),
        ("clf", LinearSVC(C=c_val, max_iter=2000)),
    ])


def _build_reference_augments(data_dir: Path) -> tuple[list[str], list[str]]:
    ref = load_h4_reference(data_dir)
    texts: list[str] = []
    labels: list[str] = []
    for g, d in ref.drugs.items():
        texts.append(_build_feature_text(g))
        labels.append(g)
        for b in d.common_brands:
            texts.append(_build_feature_text(b))
            labels.append(g)
    for combo_entry in ref.combos:
        lbl = ";".join(sorted(combo_entry.generic_components))
        texts.append(_build_feature_text(combo_entry.brand_name))
        labels.append(lbl)
    return texts, labels


def _compute_ece(y_true: np.ndarray, y_prob: np.ndarray, n_bins: int = 10) -> float:
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    n = len(y_true)
    for i in range(n_bins):
        lo, hi = bins[i], bins[i + 1]
        mask = (y_prob >= lo) & (y_prob <= hi if i == n_bins - 1 else y_prob < hi)
        if np.any(mask):
            ece += (np.sum(mask) / n) * abs(float(np.mean(y_true[mask])) - float(np.mean(y_prob[mask])))
    return float(ece)


def _extract_top1_margin(drug_pipe: Pipeline, feats: list[str]) -> tuple[list[str], np.ndarray]:
    scores = np.asarray(drug_pipe.decision_function(feats), dtype=float)
    order = np.argsort(scores, axis=1)
    best_idx = order[:, -1]
    second_idx = order[:, -2]
    top1 = scores[np.arange(len(feats)), best_idx]
    margin = top1 - scores[np.arange(len(feats)), second_idx]
    classes = drug_pipe.classes_
    preds = [str(classes[i]) for i in best_idx]
    return preds, np.column_stack([top1, margin])


def main() -> None:
    df = pd.read_csv(DATA_DIR / "train_resolution.csv", dtype=str, keep_default_na=False)
    df["target"] = df["resolved_generic"].apply(
        lambda s: ";".join(sorted(x.strip().lower() for x in s.split(";") if x.strip()))
    )
    df["is_non_drug"] = (df["target"] == "").astype(int)
    df["feat"] = df["written_token"].apply(_build_feature_text)
    aug_texts, aug_labels = _build_reference_augments(DATA_DIR)

    # 1. Independent 80/20 patient-grouped split (zero patient overlap)
    gss = GroupShuffleSplit(n_splits=1, test_size=0.20, random_state=42)
    dev_idx, hold_idx = next(gss.split(df, df["target"], groups=df["patient_id"]))
    dev_df = df.iloc[dev_idx].reset_index(drop=True)
    hold_df = df.iloc[hold_idx].reset_index(drop=True)
    assert set(dev_df["patient_id"]).isdisjoint(set(hold_df["patient_id"]))

    # 2. 5-fold GroupKFold on 80% dev split to tune C & collect OOF margins for Platt calibration
    gkf = GroupKFold(n_splits=5)
    best_cfg = {"c_drug": 2.0, "c_nd": 2.0, "nd_thresh": 0.6, "oof_acc": 0.0}
    best_oof_margins: np.ndarray | None = None
    best_oof_correct: np.ndarray | None = None

    for c_drug in (1.0, 2.0):
        oof_nd = np.zeros(len(dev_df), dtype=float)
        oof_preds = [""] * len(dev_df)
        oof_margins = np.zeros((len(dev_df), 2), dtype=float)

        for tr_i, va_i in gkf.split(dev_df, dev_df["target"], groups=dev_df["patient_id"]):
            tr_sub = dev_df.iloc[tr_i]
            va_sub = dev_df.iloc[va_i]
            assert set(tr_sub["patient_id"]).isdisjoint(set(va_sub["patient_id"]))

            nd_p = _make_non_drug_pipe(2.0)
            nd_p.fit(tr_sub["feat"].tolist(), tr_sub["is_non_drug"].values)
            oof_nd[va_i] = nd_p.predict_proba(va_sub["feat"].tolist())[:, 1]

            tr_drugs = tr_sub[tr_sub["is_non_drug"] == 0]
            dp = _make_drug_pipe(c_drug)
            dp.fit(tr_drugs["feat"].tolist() + aug_texts, tr_drugs["target"].tolist() + aug_labels)
            preds_va, x_m = _extract_top1_margin(dp, va_sub["feat"].tolist())
            oof_margins[va_i] = x_m
            for pos, row_i in enumerate(va_i):
                oof_preds[row_i] = preds_va[pos]

        for nd_t in (0.60, 0.70):
            correct_arr = np.array([
                1 if ("" if oof_nd[i] >= nd_t else oof_preds[i]) == dev_df["target"].iloc[i] else 0
                for i in range(len(dev_df))
            ])
            acc = float(np.mean(correct_arr))
            print(f"Dev 5-Fold GroupKFold | C={c_drug} nd_thresh={nd_t} -> OOF Acc: {acc:.4f}")
            if acc > best_cfg["oof_acc"]:
                best_cfg = {"c_drug": c_drug, "c_nd": 2.0, "nd_thresh": nd_t, "oof_acc": acc}
                best_oof_margins = oof_margins
                best_oof_correct = np.array([
                    1 if oof_preds[i] == dev_df["target"].iloc[i] else 0 for i in range(len(dev_df))
                ])

    # Fit Platt calibrator on dev OOF drug margins
    assert best_oof_margins is not None and best_oof_correct is not None
    dev_drug_mask = (dev_df["is_non_drug"] == 0).values
    platt = LogisticRegression(C=1.0, max_iter=200)
    platt.fit(best_oof_margins[dev_drug_mask], best_oof_correct[dev_drug_mask])

    # 3. Evaluate unbiased generalization & calibration on 20% unseen holdout patients
    dev_nd = _make_non_drug_pipe(best_cfg["c_nd"]).fit(dev_df["feat"].tolist(), dev_df["is_non_drug"].values)
    dev_drugs = dev_df[dev_df["is_non_drug"] == 0]
    dev_dp = _make_drug_pipe(best_cfg["c_drug"]).fit(
        dev_drugs["feat"].tolist() + aug_texts, dev_drugs["target"].tolist() + aug_labels
    )
    hold_nd_probs = dev_nd.predict_proba(hold_df["feat"].tolist())[:, 1]
    hold_preds, hold_margins = _extract_top1_margin(dev_dp, hold_df["feat"].tolist())
    hold_cal_probs = platt.predict_proba(hold_margins)[:, 1]

    hold_exact = np.array([
        1 if ("" if hold_nd_probs[i] >= best_cfg["nd_thresh"] else hold_preds[i]) == hold_df["target"].iloc[i] else 0
        for i in range(len(hold_df))
    ])
    hold_drug_mask = (hold_df["is_non_drug"] == 0).values
    hold_drug_correct = np.array([
        1 if hold_preds[i] == hold_df["target"].iloc[i] else 0 for i in range(len(hold_df))
    ])[hold_drug_mask]
    hold_drug_probs = hold_cal_probs[hold_drug_mask]

    hold_acc = float(np.mean(hold_exact))
    hold_ece = _compute_ece(hold_drug_correct, hold_drug_probs)
    hold_brier = float(brier_score_loss(hold_drug_correct, hold_drug_probs))
    print(f"Holdout (20% unseen patients, n={len(hold_df)}): Acc={hold_acc:.4f}, ECE={hold_ece:.4f}, Brier={hold_brier:.4f}")

    # 4. Refit final frozen model on 100% of train_resolution + full OOF Platt calibrator
    final_nd = _make_non_drug_pipe(best_cfg["c_nd"]).fit(df["feat"].tolist(), df["is_non_drug"].values)
    tr_drugs_all = df[df["is_non_drug"] == 0]
    final_dp = _make_drug_pipe(best_cfg["c_drug"]).fit(
        tr_drugs_all["feat"].tolist() + aug_texts, tr_drugs_all["target"].tolist() + aug_labels
    )

    ARTIFACT_PATH.parent.mkdir(parents=True, exist_ok=True)
    bundle = {
        "non_drug_pipe": final_nd,
        "drug_pipe": final_dp,
        "platt_calibrator": platt,
        "non_drug_threshold": best_cfg["nd_thresh"],
        "drug_threshold": 0.45,
        "cv_metrics": best_cfg,
        "holdout_metrics": {
            "holdout_patients": int(hold_df["patient_id"].nunique()),
            "holdout_entries": int(len(hold_df)),
            "holdout_exact_acc": round(hold_acc, 4),
            "holdout_ece": round(hold_ece, 4),
            "holdout_brier": round(hold_brier, 4),
        },
    }
    joblib.dump(bundle, ARTIFACT_PATH, compress=3)

    metadata = {
        "model_family": "TF-IDF(char_wb 2-5 + word 1-2) + LogisticRegression(non_drug) + LinearSVC + PlattCalibration",
        "random_state": 42,
        "dev_patients": int(dev_df["patient_id"].nunique()),
        "holdout_patients": int(hold_df["patient_id"].nunique()),
        "cv_metrics": best_cfg,
        "holdout_metrics": bundle["holdout_metrics"],
        "artifact_path": str(ARTIFACT_PATH.relative_to(BACKEND_DIR.parent)),
    }
    METADATA_PATH.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    loaded = H4MLResolver(bundle)
    print("Frozen artifact:", ARTIFACT_PATH)
    print("Sample ('T Arikipt OD night'):", loaded.predict("T Arikipt OD night"))


if __name__ == "__main__":
    main()
