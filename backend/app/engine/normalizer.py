"""Name normalization for medication resolution.

Preserves enough structure to distinguish clinically different products while
stripping dosage forms and embedded strength tokens (e.g. 'Brufen 400mg' -> 'brufen').
"""
from __future__ import annotations

from dataclasses import dataclass
import re

_DOSAGE_FORM_TOKENS = {
    "tab",
    "tablet",
    "tabs",
    "tablets",
    "cap",
    "capsule",
    "caps",
    "capsules",
    "syr",
    "syrup",
    "susp",
    "suspension",
    "inj",
    "injection",
    "vial",
    "cream",
    "ointment",
    "gel",
    "drops",
    "drop",
    "sr",
    "er",
    "xr",
    "cr",
    "mr",
}

_RELEASE_TOKENS = {"sr", "er", "xr", "cr", "mr", "dr", "ec", "ir"}
_ROUTE_TOKENS = {
    "po", "oral", "iv", "intravenous", "im", "intramuscular",
    "sc", "subcut", "subcutaneous", "topical", "ophthalmic",
    "otic", "nasal", "rectal", "inhaled", "inhalation",
}

_CONCENTRATION_OR_STRENGTH_PATTERN = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:mg|ml|mcg|g|iu|%|units?)\s*(?:/\s*\d*(?:\.\d+)?\s*(?:ml|l|mg|g))?\b",
    re.IGNORECASE,
)

_STRENGTH_PATTERN = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:mg|ml|mcg|g|iu|%|units?)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class StructuredMedicationParse:
    """Dual output from the single authoritative normalizer: search key + preserved attributes."""

    raw_text: str
    normalized_name: str
    strength_text: str | None
    dosage_form_tokens: tuple[str, ...]
    release_tokens: tuple[str, ...]
    route_tokens: tuple[str, ...] = ()


def parse_medication_input(raw: str) -> StructuredMedicationParse:
    """Parse raw medication input into a search key without discarding formulation attributes."""
    if not raw:
        return StructuredMedicationParse("", "", None, (), (), ())

    all_strengths = [
        " ".join(m.group(0).split()).strip()
        for m in _CONCENTRATION_OR_STRENGTH_PATTERN.finditer(raw)
    ]
    strength_text = " + ".join(all_strengths) if all_strengths else None

    cleaned = raw.strip().lower().replace("&", " and ")
    cleaned = _CONCENTRATION_OR_STRENGTH_PATTERN.sub(" ", cleaned)
    cleaned = re.sub(r"[^\w\s]", " ", cleaned)
    tokens = [t for t in cleaned.split() if t]

    form_tokens: list[str] = []
    release_tokens: list[str] = []
    route_tokens: list[str] = []
    kept: list[str] = []
    for tok in tokens:
        if tok in _RELEASE_TOKENS:
            release_tokens.append(tok)
        elif tok in _ROUTE_TOKENS:
            route_tokens.append(tok)
        elif tok in _DOSAGE_FORM_TOKENS:
            form_tokens.append(tok)
        else:
            kept.append(tok)

    return StructuredMedicationParse(
        raw_text=raw,
        normalized_name=" ".join(kept),
        strength_text=strength_text,
        dosage_form_tokens=tuple(form_tokens),
        release_tokens=tuple(release_tokens),
        route_tokens=tuple(route_tokens),
    )


def extract_strength(raw: str) -> str | None:
    """Extract strength token if present, e.g. 'metformin 500mg' -> '500mg'."""
    match = _STRENGTH_PATTERN.search(raw or "")
    return match.group(0).strip() if match else None


def normalize_name(raw: str) -> str:
    """Lowercase, strip embedded strengths, punctuation, and dosage-form tokens."""
    if not raw:
        return ""
    text = raw.strip().lower()
    text = text.replace("&", " and ")
    text = _STRENGTH_PATTERN.sub(" ", text)
    text = re.sub(r"[^\w\s]", " ", text)
    tokens = [t for t in text.split() if t]
    kept = [t for t in tokens if t not in _DOSAGE_FORM_TOKENS]
    return " ".join(kept)


def normalize_brand_or_generic(raw: str) -> str:
    """Normalize a name for exact index lookup."""
    return normalize_name(raw)
