from __future__ import annotations

import re
from dataclasses import dataclass

ABBREVIATION_DICT_VERSION = "abbr-9.1.0"


@dataclass(frozen=True, slots=True)
class AbbreviationResolution:
    original_value: str
    normalized_value: str | None
    category: str  # dosage_form | release | route | frequency | ambiguous
    rule_version: str
    ambiguous: bool
    confidence: float
    note: str | None = None


_FORM_ABBR: dict[str, str] = {
    "tab": "tablet",
    "tabs": "tablet",
    "tablet": "tablet",
    "cap": "capsule",
    "caps": "capsule",
    "capsule": "capsule",
    "syr": "syrup",
    "syrup": "syrup",
    "inj": "injection",
    "injection": "injection",
    "susp": "suspension",
    "suspension": "suspension",
    "sol": "solution",
    "solution": "solution",
    "oint": "ointment",
    "crm": "cream",
    "drops": "drops",
    "inh": "inhaler",
}

_RELEASE_ABBR: dict[str, str] = {
    "sr": "sustained_release",
    "er": "extended_release",
    "xr": "extended_release",
    "cr": "controlled_release",
    "mr": "modified_release",
    "dr": "delayed_release",
    "ir": "immediate_release",
    "xl": "extended_release",
}

_ROUTE_ABBR: dict[str, str] = {
    "po": "oral",
    "oral": "oral",
    "iv": "intravenous",
    "im": "intramuscular",
    "sc": "subcutaneous",
    "sq": "subcutaneous",
    "sl": "sublingual",
    "top": "topical",
    "topical": "topical",
    "pr": "rectal",
    "inh": "inhalation",
}

_FREQ_UNAMBIGUOUS: dict[str, str] = {
    "bd": "twice_daily",
    "bid": "twice_daily",
    "tds": "three_times_daily",
    "tid": "three_times_daily",
    "qid": "four_times_daily",
    "hs": "at_bedtime",
    "sos": "as_needed",
    "prn": "as_needed",
}


def resolve_abbreviation(token: str, *, context_text: str = "") -> AbbreviationResolution | None:
    """Resolve a prescribing abbreviation with explicit ambiguity preservation."""
    clean = re.sub(r"[^a-z0-9]", "", token.lower())
    if not clean:
        return None
    ctx = context_text.lower()

    if clean == "od":
        # OD can mean once daily OR oculus dexter (right eye) in ophthalmic context.
        if any(w in ctx for w in ("eye", "ophthalmic", "drops", "oculus")):
            return AbbreviationResolution(
                original_value=token,
                normalized_value=None,
                category="ambiguous",
                rule_version=ABBREVIATION_DICT_VERSION,
                ambiguous=True,
                confidence=0.4,
                note="OD is ambiguous between 'once daily' and 'right eye (oculus dexter)' in ophthalmic context.",
            )
        return AbbreviationResolution(
            original_value=token,
            normalized_value="once_daily",
            category="frequency",
            rule_version=ABBREVIATION_DICT_VERSION,
            ambiguous=False,
            confidence=0.9,
            note="Interpreted as once daily outside ophthalmic context; confirm against source.",
        )

    if clean in _FORM_ABBR:
        return AbbreviationResolution(
            original_value=token,
            normalized_value=_FORM_ABBR[clean],
            category="dosage_form",
            rule_version=ABBREVIATION_DICT_VERSION,
            ambiguous=False,
            confidence=0.95,
        )
    if clean in _RELEASE_ABBR:
        return AbbreviationResolution(
            original_value=token,
            normalized_value=_RELEASE_ABBR[clean],
            category="release",
            rule_version=ABBREVIATION_DICT_VERSION,
            ambiguous=False,
            confidence=0.92,
        )
    if clean in _ROUTE_ABBR:
        return AbbreviationResolution(
            original_value=token,
            normalized_value=_ROUTE_ABBR[clean],
            category="route",
            rule_version=ABBREVIATION_DICT_VERSION,
            ambiguous=False,
            confidence=0.95,
        )
    if clean in _FREQ_UNAMBIGUOUS:
        return AbbreviationResolution(
            original_value=token,
            normalized_value=_FREQ_UNAMBIGUOUS[clean],
            category="frequency",
            rule_version=ABBREVIATION_DICT_VERSION,
            ambiguous=False,
            confidence=0.95,
        )
    return None
