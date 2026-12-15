from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any


def _levenshtein(seq_a: list[str] | str, seq_b: list[str] | str) -> int:
    n, m = len(seq_a), len(seq_b)
    if n == 0:
        return m
    if m == 0:
        return n
    prev = list(range(m + 1))
    for i in range(1, n + 1):
        curr = [i] + [0] * m
        ca = seq_a[i - 1]
        for j in range(1, m + 1):
            cost = 0 if ca == seq_b[j - 1] else 1
            curr[j] = min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + cost)
        prev = curr
    return prev[m]


def character_error_rate(reference: str, hypothesis: str) -> float:
    ref = " ".join(reference.split())
    hyp = " ".join(hypothesis.split())
    if not ref:
        return 0.0 if not hyp else 1.0
    return round(_levenshtein(ref, hyp) / len(ref), 4)


def word_error_rate(reference: str, hypothesis: str) -> float:
    ref_words = reference.split()
    hyp_words = hypothesis.split()
    if not ref_words:
        return 0.0 if not hyp_words else 1.0
    return round(_levenshtein(ref_words, hyp_words) / len(ref_words), 4)


def _norm_token(val: str | None) -> str:
    if not val:
        return ""
    return re.sub(r"\s+", " ", val.strip().lower())


def _token_present(expected: str | None, text_lower: str) -> bool:
    if not expected:
        return False
    norm = _norm_token(expected)
    if norm in text_lower:
        return True
    # Allow compact unit spacing like "500mg" vs "500 mg"
    compact = norm.replace(" ", "")
    return compact in text_lower.replace(" ", "")


@dataclass(frozen=True, slots=True)
class FieldEvaluationResult:
    med_name_hits: int
    med_name_total: int
    strength_hits: int
    strength_total: int
    dose_hits: int
    dose_total: int
    frequency_hits: int
    frequency_total: int
    route_hits: int
    route_total: int
    duration_hits: int
    duration_total: int
    unreadable_total: int
    unreadable_abstained: int
    errors_by_severity: dict[str, int]


def evaluate_prescription_fields(
    ground_truth_items: list[dict[str, Any]],
    predicted_text: str,
) -> FieldEvaluationResult:
    text_lower = _norm_token(predicted_text)
    med_hits = med_total = 0
    str_hits = str_total = 0
    dose_hits = dose_total = 0
    freq_hits = freq_total = 0
    route_hits = route_total = 0
    dur_hits = dur_total = 0
    unreadable_total = unreadable_abstained = 0
    errors: dict[str, int] = {
        "medication_name_substitution": 0,
        "strength_substitution": 0,
        "decimal_point_loss": 0,
        "unit_substitution": 0,
        "dose_error": 0,
        "frequency_error": 0,
        "route_error": 0,
        "duration_error": 0,
    }

    for item in ground_truth_items:
        med_state = item.get("medication_name_state", "present")
        med_name = item.get("medication_name")
        if med_state == "unreadable":
            unreadable_total += 1
            if not med_name or not _token_present(med_name, text_lower):
                unreadable_abstained += 1
        elif med_name:
            med_total += 1
            if _token_present(med_name, text_lower):
                med_hits += 1
            else:
                errors["medication_name_substitution"] += 1

        strength = item.get("strength")
        if strength and item.get("strength_state", "present") == "present":
            str_total += 1
            if _token_present(strength, text_lower):
                str_hits += 1
            else:
                errors["strength_substitution"] += 1
                if "." in strength and strength.replace(".", "") in predicted_text:
                    errors["decimal_point_loss"] += 1
                num_match = re.match(r"^(\d+(?:\.\d+)?)\s*([a-zA-Z]+)", strength.strip())
                if num_match and num_match.group(1) in text_lower and num_match.group(2).lower() not in text_lower:
                    errors["unit_substitution"] += 1

        for field_key, counter_name, err_key in (
            ("dose", "dose", "dose_error"),
            ("frequency", "frequency", "frequency_error"),
            ("route", "route", "route_error"),
            ("duration", "duration", "duration_error"),
        ):
            val = item.get(field_key)
            if val and item.get(f"{field_key}_state", "present") == "present":
                if counter_name == "dose":
                    dose_total += 1
                    if _token_present(val, text_lower):
                        dose_hits += 1
                    else:
                        errors[err_key] += 1
                elif counter_name == "frequency":
                    freq_total += 1
                    if _token_present(val, text_lower):
                        freq_hits += 1
                    else:
                        errors[err_key] += 1
                elif counter_name == "route":
                    route_total += 1
                    if _token_present(val, text_lower):
                        route_hits += 1
                    else:
                        errors[err_key] += 1
                elif counter_name == "duration":
                    dur_total += 1
                    if _token_present(val, text_lower):
                        dur_hits += 1
                    else:
                        errors[err_key] += 1

    return FieldEvaluationResult(
        med_name_hits=med_hits,
        med_name_total=med_total,
        strength_hits=str_hits,
        strength_total=str_total,
        dose_hits=dose_hits,
        dose_total=dose_total,
        frequency_hits=freq_hits,
        frequency_total=freq_total,
        route_hits=route_hits,
        route_total=route_total,
        duration_hits=dur_hits,
        duration_total=dur_total,
        unreadable_total=unreadable_total,
        unreadable_abstained=unreadable_abstained,
        errors_by_severity=errors,
    )


def compute_calibration_summary(samples: list[tuple[float | None, bool]]) -> dict[str, Any]:
    """Summarize accuracy across confidence bands for confidence-capable providers."""
    scored = [(conf, ok) for conf, ok in samples if conf is not None]
    if not scored:
        return {"confidence_supported": False, "bands": {}}
    bands = {"low (<0.6)": [0, 0], "medium (0.6-0.85)": [0, 0], "high (>=0.85)": [0, 0]}
    for conf, ok in scored:
        key = "low (<0.6)" if conf < 0.6 else ("medium (0.6-0.85)" if conf < 0.85 else "high (>=0.85)")
        bands[key][1] += 1
        if ok:
            bands[key][0] += 1
    return {
        "confidence_supported": True,
        "bands": {
            k: {
                "count": v[1],
                "exact_matches": v[0],
                "accuracy": round(v[0] / v[1], 4) if v[1] else None,
            }
            for k, v in bands.items()
        },
    }
