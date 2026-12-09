"""Name normalization for medication resolution.

Preserves enough structure to distinguish clinically different products while
stripping dosage forms and embedded strength tokens (e.g. 'Brufen 400mg' -> 'brufen').
"""
from __future__ import annotations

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

_STRENGTH_PATTERN = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:mg|ml|mcg|g|iu|%|units?)\b",
    re.IGNORECASE,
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
