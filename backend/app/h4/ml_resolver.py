"""ML-assisted medication identity resolver for HC-04.

Combines character n-gram TF-IDF + tuned LogisticRegression (Stage A non-drug gate
and Stage B canonical generic/combination classifier) trained with GroupKFold CV
on unseen-patient splits, serialized to ``backend/app/h4/artifacts/h4_ml_resolver.joblib``.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import re
from typing import Any

import joblib
import numpy as np

_ARTIFACT_PATH = Path(__file__).resolve().parent / "artifacts" / "h4_ml_resolver.joblib"

_NOISE_PREFIX_RE = re.compile(r"^\s*(?:x|stop(?:ped)?|d/c|hold|omit(?:ted)?)\s+", re.IGNORECASE)
_DOSE_TAIL_RE = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|g|gm|ml|iu|u|%)?(?:/\d+(?:\.\d+)?\s*(?:mg|mcg|ml))?\b"
    r"|\b\d+-\d+-\d+\b|\b(?:od|bd|tds|qid|hs|sos|prn|bid|tid|bbf|abf|sr|xr|er|cr|ds|tab|tabs|cap|caps|inj|syp|syr|mdi|rotacap|inh|puff|puffs|night|morning|daily|weekly|continue|cont|stopped|stop|hold|d/c|discontinued|discont\.?|omitted|omit|withheld|withdrawn)\b",
    re.IGNORECASE,
)


def normalize_for_ml(text: str) -> str:
    """Normalize a raw written medication token for ML char-ngram feature extraction."""
    s = _NOISE_PREFIX_RE.sub("", text.strip().lower())
    s = re.sub(r"[()\[\],]", " ", s)
    s = _DOSE_TAIL_RE.sub(" ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s or text.strip().lower()


@dataclass(frozen=True, slots=True)
class MLResolutionPrediction:
    generics: tuple[str, ...]
    confidence: float
    is_non_drug: bool
    non_drug_prob: float


class H4MLResolver:
    """Inference wrapper around the trained H4 TF-IDF + LinearSVC + Platt-calibrated bundle."""

    def __init__(self, bundle: dict[str, Any]) -> None:
        self.non_drug_pipe = bundle["non_drug_pipe"]
        self.drug_pipe = bundle["drug_pipe"]
        self.platt_calibrator = bundle.get("platt_calibrator")
        self.classes: list[str] = list(self.drug_pipe.classes_)
        self.non_drug_threshold: float = float(bundle.get("non_drug_threshold", 0.65))
        self.drug_threshold: float = float(bundle.get("drug_threshold", 0.45))

    def predict(self, written_token: str) -> MLResolutionPrediction:
        text_raw = " ".join(written_token.strip().lower().split())
        text_clean = normalize_for_ml(written_token)
        feat = f"{text_clean} | {text_raw}"

        nd_prob = float(self.non_drug_pipe.predict_proba([feat])[0][1])
        if nd_prob >= self.non_drug_threshold:
            return MLResolutionPrediction(
                generics=(),
                confidence=round(nd_prob, 4),
                is_non_drug=True,
                non_drug_prob=nd_prob,
            )

        if hasattr(self.drug_pipe, "predict_proba"):
            probs = self.drug_pipe.predict_proba([feat])[0]
            best_idx = int(probs.argmax())
            best_prob = float(probs[best_idx])
        else:
            scores = np.asarray(self.drug_pipe.decision_function([feat])[0], dtype=float)
            order = np.argsort(scores)
            best_idx = int(order[-1])
            top1 = float(scores[best_idx])
            margin = float(top1 - scores[order[-2]]) if len(order) >= 2 else top1
            if self.platt_calibrator is not None:
                best_prob = float(self.platt_calibrator.predict_proba([[top1, margin]])[0][1])
            else:
                best_prob = float(1.0 / (1.0 + np.exp(-max(-10.0, min(10.0, margin * 2.0)))))
        best_label = self.classes[best_idx]
        generics = tuple(g.strip() for g in best_label.split(";") if g.strip())
        return MLResolutionPrediction(
            generics=generics,
            confidence=round(best_prob, 4),
            is_non_drug=False,
            non_drug_prob=nd_prob,
        )


@lru_cache(maxsize=1)
def load_h4_ml_resolver(artifact_path: Path | None = None) -> H4MLResolver | None:
    path = artifact_path or _ARTIFACT_PATH
    if not path.exists():
        return None
    bundle = joblib.load(path)
    return H4MLResolver(bundle)
