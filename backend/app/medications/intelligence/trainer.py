from __future__ import annotations

import json
import pickle
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
from lightgbm import LGBMClassifier
from sklearn.calibration import CalibratedClassifierCV
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss
from sklearn.model_selection import GroupShuffleSplit

from .dataset import DATASET_VERSION, CandidatePairExample, build_med_rank_v1_dataset
from .features import FEATURE_NAMES, FEATURE_VERSION

MODEL_ARTIFACT_VERSION = "ranker-9.2.0"
DEFAULT_ARTIFACT_DIR = Path(__file__).resolve().parent / "artifacts"


def _heuristic_score(vec: tuple[float, ...]) -> float:
    # Feature order: fuzz_ratio(0), token_sort(1), exact_name(2), jaccard(3), exact_ing(4),
    # strength_match(5), strength_mismatch(6), form_match(7), form_mismatch(8), route_match(9), release_mismatch(10), missing(11)
    base = 0.38 * vec[0] + 0.20 * vec[3] + 0.16 * vec[5] + 0.12 * vec[7] + 0.14 * vec[2]
    if vec[6] > 0 or vec[8] > 0 or vec[10] > 0:
        base *= 0.65
    return float(max(0.0, min(1.0, base)))


def expected_calibration_error(y_true: np.ndarray, y_prob: np.ndarray, n_bins: int = 5) -> float:
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    n = len(y_true)
    if n == 0:
        return 0.0
    for i in range(n_bins):
        lo, hi = bins[i], bins[i + 1]
        mask = (y_prob >= lo) & (y_prob <= hi if i == n_bins - 1 else y_prob < hi)
        if np.any(mask):
            acc = float(np.mean(y_true[mask]))
            conf = float(np.mean(y_prob[mask]))
            ece += (np.sum(mask) / n) * abs(acc - conf)
    return round(float(ece), 4)


def _evaluate_ranking(examples: list[CandidatePairExample], scores: np.ndarray, *, threshold: float = 0.70) -> dict[str, Any]:
    by_q: dict[str, list[tuple[CandidatePairExample, float]]] = {}
    for ex, sc in zip(examples, scores, strict=True):
        by_q.setdefault(ex.query_id, []).append((ex, float(sc)))

    r1_hits = 0
    mrr_sum = 0.0
    ndcg_sum = 0.0
    false_matches = 0
    abstained = 0
    for _qid, pairs in by_q.items():
        ranked = sorted(pairs, key=lambda x: x[1], reverse=True)
        top_ex, top_sc = ranked[0]
        if top_sc < threshold:
            abstained += 1
        elif top_ex.label == 0:
            false_matches += 1
        if top_ex.label == 1:
            r1_hits += 1
        for rank_idx, (ex, _sc) in enumerate(ranked, start=1):
            if ex.label == 1:
                mrr_sum += 1.0 / rank_idx
                ndcg_sum += 1.0 / np.log2(rank_idx + 1)
                break

    q_cnt = max(1, len(by_q))
    y_true = np.array([ex.label for ex in examples], dtype=float)
    brier = round(float(brier_score_loss(y_true, np.clip(scores, 0.0, 1.0))), 4)
    ece = expected_calibration_error(y_true, np.clip(scores, 0.0, 1.0))
    return {
        "queries": len(by_q),
        "recall_at_1": round(r1_hits / q_cnt, 4),
        "mrr": round(mrr_sum / q_cnt, 4),
        "ndcg_at_5": round(ndcg_sum / q_cnt, 4),
        "false_match_rate": round(false_matches / q_cnt, 4),
        "abstention_rate": round(abstained / q_cnt, 4),
        "brier_score": brier,
        "ece": ece,
    }


def train_and_evaluate_rankers(artifact_dir: Path = DEFAULT_ARTIFACT_DIR) -> dict[str, Any]:
    """Train LogisticRegression and LightGBM on identity-grouped splits, calibrate, and benchmark vs heuristic."""
    examples = build_med_rank_v1_dataset()
    X = np.array([ex.features for ex in examples], dtype=float)
    y = np.array([ex.label for ex in examples], dtype=int)
    groups = np.array([ex.identity_group for ex in examples])

    splitter = GroupShuffleSplit(n_splits=1, test_size=0.3, random_state=42)
    train_idx, test_idx = next(splitter.split(X, y, groups=groups))

    X_train, y_train = X[train_idx], y[train_idx]
    X_test = X[test_idx]
    test_examples = [examples[i] for i in test_idx]

    # Exp A: Existing Heuristic Baseline
    heur_scores = np.array([_heuristic_score(ex.features) for ex in test_examples], dtype=float)
    heur_metrics = _evaluate_ranking(test_examples, heur_scores)

    # Exp B: Calibrated Logistic Regression
    lr_base = LogisticRegression(max_iter=1000, random_state=42)
    lr_cal = CalibratedClassifierCV(lr_base, method="sigmoid", cv=3)
    lr_cal.fit(X_train, y_train)
    lr_probs = lr_cal.predict_proba(X_test)[:, 1]
    lr_metrics = _evaluate_ranking(test_examples, lr_probs)

    # Exp C: Calibrated LightGBM
    lgbm_base = LGBMClassifier(
        n_estimators=60,
        max_depth=4,
        num_leaves=15,
        learning_rate=0.08,
        min_child_samples=5,
        random_state=42,
        verbose=-1,
    )
    lgbm_cal = CalibratedClassifierCV(lgbm_base, method="isotonic", cv=3)
    lgbm_cal.fit(X_train, y_train)
    lgbm_probs = lgbm_cal.predict_proba(X_test)[:, 1]
    lgbm_metrics = _evaluate_ranking(test_examples, lgbm_probs)

    artifact_dir.mkdir(parents=True, exist_ok=True)
    # Select best calibrated model (prefer LightGBM if >= LogisticRegression MRR, else LogisticRegression)
    best_name = "lightgbm_isotonic" if lgbm_metrics["mrr"] >= lr_metrics["mrr"] else "logreg_platt"
    best_model = lgbm_cal if best_name == "lightgbm_isotonic" else lr_cal

    model_path = artifact_dir / "ranker_model.pkl"
    with model_path.open("wb") as f:
        pickle.dump(
            {
                "model_version": MODEL_ARTIFACT_VERSION,
                "model_name": best_name,
                "feature_version": FEATURE_VERSION,
                "feature_names": FEATURE_NAMES,
                "dataset_version": DATASET_VERSION,
                "estimator": best_model,
            },
            f,
        )

    report = {
        "model_version": MODEL_ARTIFACT_VERSION,
        "dataset_version": DATASET_VERSION,
        "feature_version": FEATURE_VERSION,
        "trained_at": datetime.now(UTC).isoformat(),
        "train_pairs": int(len(train_idx)),
        "test_pairs": int(len(test_idx)),
        "selected_model": best_name,
        "experiments": {
            "heuristic_baseline": heur_metrics,
            "logistic_regression_platt": lr_metrics,
            "lightgbm_isotonic": lgbm_metrics,
        },
        "approval_status": "pending_governance_review",
        "limitations": [
            "Trained on curated non-PHI synthetic/catalogue pairs (med-rank-v1), not live clinical EHR labels.",
            "Calibrated scores are not independent clinical probabilities without larger held-out validation.",
            "Hard attribute contradictions always override model scores.",
        ],
    }
    (artifact_dir / "benchmark_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report
