from __future__ import annotations

import hashlib
import hmac
import pickle
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import numpy as np

from app.medications.entities import extract_medication_entity
from app.medications.shared_contracts import MedicationIdentity, RankedCandidateResult

from .features import FEATURE_VERSION, extract_pair_features
from .trainer import DEFAULT_ARTIFACT_DIR, MODEL_ARTIFACT_VERSION, _heuristic_score

AmbiguityStatus = Literal[
    "strong_candidate",
    "multiple_plausible",
    "insufficient_evidence",
    "hard_contradiction",
    "no_candidate",
]


@dataclass(frozen=True)
class ActiveDeployedModel:
    model_id: str
    version: str
    artifact_path: Path
    expected_sha256: str
    expected_signature: str
    signing_key: bytes


_ACTIVE_DEPLOYED_MODEL: ActiveDeployedModel | None = None


def set_active_deployed_model(model: ActiveDeployedModel | None) -> None:
    """Set or clear the active governed model artifact used by rank_candidates_ml."""
    global _ACTIVE_DEPLOYED_MODEL
    _ACTIVE_DEPLOYED_MODEL = model


def get_active_deployed_model() -> ActiveDeployedModel | None:
    """Return the currently active governed model pointer, if any."""
    return _ACTIVE_DEPLOYED_MODEL


def verify_and_load_signed_bundle(
    artifact_path: Path,
    *,
    expected_sha256: str,
    expected_signature: str,
    signing_key: bytes,
) -> dict[str, Any] | None:
    """Verify SHA-256 and HMAC-SHA256 signature BEFORE deserializing a pickle bundle."""
    if not artifact_path.exists():
        return None
    raw = artifact_path.read_bytes()
    actual_sha = hashlib.sha256(raw).hexdigest()
    if not hmac.compare_digest(actual_sha, expected_sha256):
        return None
    actual_sig = hmac.new(signing_key, raw, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(actual_sig, expected_signature):
        return None
    try:
        data = pickle.loads(raw)
    except Exception:
        return None
    if not isinstance(data, dict) or data.get("feature_version") != FEATURE_VERSION:
        return None
    return data


@lru_cache
def _load_model_bundle(artifact_path_str: str) -> dict[str, Any] | None:
    p = Path(artifact_path_str)
    if not p.exists():
        return None
    try:
        with p.open("rb") as f:
            data = pickle.load(f)
    except Exception:
        return None
    if not isinstance(data, dict) or data.get("feature_version") != FEATURE_VERSION:
        return None
    return data


def rank_candidates_ml(
    query_text: str,
    candidates: list[dict[str, Any]],
    *,
    query_ingredients: list[str] | None = None,
    catalogue_version: str | None = None,
    artifact_dir: Path = DEFAULT_ARTIFACT_DIR,
) -> tuple[list[RankedCandidateResult], AmbiguityStatus, str | None]:
    """Rank candidates with calibrated ML scores while enforcing hard contradiction & abstention guards."""
    if not candidates:
        return [], "no_candidate", "No matching catalogue candidates were retrieved."

    q_id, _abbrs, q_missing = extract_medication_entity(query_text, known_ingredients=query_ingredients)
    active = _ACTIVE_DEPLOYED_MODEL
    bundle: dict[str, Any] | None = None
    if active is not None and artifact_dir == DEFAULT_ARTIFACT_DIR:
        bundle = verify_and_load_signed_bundle(
            active.artifact_path,
            expected_sha256=active.expected_sha256,
            expected_signature=active.expected_signature,
            signing_key=active.signing_key,
        )
    elif active is not None and active.artifact_path.parent.resolve() == artifact_dir.resolve():
        bundle = verify_and_load_signed_bundle(
            active.artifact_path,
            expected_sha256=active.expected_sha256,
            expected_signature=active.expected_signature,
            signing_key=active.signing_key,
        )
    else:
        bundle = _load_model_bundle(str(artifact_dir / "ranker_model.pkl"))
    estimator = bundle["estimator"] if bundle else None
    model_ver = str(bundle["model_version"]) if bundle else f"{MODEL_ARTIFACT_VERSION}-heuristic-fallback"

    scored: list[tuple[dict[str, Any], float, float | None, list[str], list[str]]] = []
    for cand in candidates:
        c_label = str(cand.get("canonical_name") or cand.get("display_name") or "")
        c_ings = cand.get("ingredients") or []
        c_id = MedicationIdentity(
            product_id=cand.get("product_id"),
            clinical_concept_id=cand.get("concept_id"),
            product_name=c_label,
            strength_text=cand.get("strength_text"),
            dosage_form=cand.get("dosage_form"),
            route=cand.get("route"),
            release_characteristic=cand.get("release_characteristic"),
            catalogue_version_id=catalogue_version,
        )
        if c_ings:
            from app.medications.shared_contracts import IngredientComponent

            c_id = c_id.model_copy(
                update={
                    "ingredients": [
                        IngredientComponent(name=str(i), normalized_name=str(i).lower(), provenance="catalogue")
                        for i in c_ings
                    ]
                }
            )

        fv = extract_pair_features(q_id, query_text, c_id, c_label)
        if estimator is not None:
            prob = float(estimator.predict_proba(np.array([fv.values], dtype=float))[0, 1])
            raw_score = prob
            cal_prob: float | None = round(prob, 4)
        else:
            raw_score = _heuristic_score(fv.values)
            cal_prob = None

        # Hard contradiction guard: penalize score for sorting & flag contradiction
        sort_score = raw_score * 0.4 if fv.contradiction_flags else raw_score
        scored.append((cand, sort_score, cal_prob, fv.contradiction_flags, fv.missing_attributes))

    scored.sort(key=lambda item: item[1], reverse=True)
    top_cand, top_sort, top_cal, top_contradictions, top_missing = scored[0]
    second_sort = scored[1][1] if len(scored) > 1 else 0.0
    margin = round(max(0.0, top_sort - second_sort), 4)

    ranked_results: list[RankedCandidateResult] = []
    for rank_idx, (cand, raw_s, cal_p, c_flags, m_attrs) in enumerate(scored, start=1):
        abst_reason: str | None = None
        if c_flags:
            abst_reason = f"Hard attribute contradiction: {', '.join(c_flags)}"
        elif (cal_p if cal_p is not None else raw_s) < 0.55:
            abst_reason = "Calibrated confidence below acceptance threshold (0.55)."
        ranked_results.append(
            RankedCandidateResult(
                candidate_id=str(cand.get("target_id") or cand.get("concept_id") or cand.get("product_id") or rank_idx),
                target_type=str(cand.get("target_type") or "concept"),
                canonical_name=str(cand.get("canonical_name") or cand.get("display_name") or ""),
                concept_id=cand.get("concept_id"),
                product_id=cand.get("product_id"),
                rank=rank_idx,
                raw_model_score=round(raw_s, 4),
                calibrated_probability=cal_p,
                top_candidate_margin=margin if rank_idx == 1 else 0.0,
                contradiction_flags=c_flags,
                missing_attributes=m_attrs,
                abstention_reason=abst_reason,
                model_version=model_ver,
                catalogue_version=catalogue_version,
            )
        )

    if top_contradictions:
        return ranked_results, "hard_contradiction", f"Hard attribute contradiction on top candidate: {', '.join(top_contradictions)}"
    if len(scored) > 1 and margin < 0.08 and second_sort >= 0.60:
        return ranked_results, "multiple_plausible", "Multiple plausible candidates within 0.08 probability margin."
    if (top_cal if top_cal is not None else top_sort) < 0.55 or len(q_missing) >= 3:
        return ranked_results, "insufficient_evidence", "Insufficient evidence or low calibrated probability; clinician review required."
    return ranked_results, "strong_candidate", None
