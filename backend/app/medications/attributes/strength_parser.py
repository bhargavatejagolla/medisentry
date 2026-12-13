from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import re

from .unit_registry import convert_unit, lookup_unit

_CONCENTRATION_RE = re.compile(
    r"^(?P<num_val>\d+(?:\.\d+)?)\s*(?P<num_unit>[a-zA-Z%µ.]+)\s*/\s*(?P<den_val>\d+(?:\.\d+)?)?\s*(?P<den_unit>[a-zA-Zµ.]+)\s*$"
)
_SIMPLE_STRENGTH_RE = re.compile(
    r"^(?P<val>\d+(?:\.\d+)?)\s*(?P<unit>% w/v|% w/w|% v/v|[a-zA-Z%µ.]+)\s*$"
)


@dataclass(frozen=True, slots=True)
class ParsedStrength:
    raw_text: str
    raw_value: Decimal | None
    raw_unit: str | None
    denominator_value: Decimal | None
    denominator_unit: str | None
    is_concentration: bool
    strength_basis: str  # per_unit | per_volume | ratio | unknown
    verification_status: str  # provisional | missing | unsupported


@dataclass(frozen=True, slots=True)
class NormalizedStrength:
    parsed: ParsedStrength
    normalized_value: Decimal | None
    normalized_unit: str | None
    normalized_concentration_value: Decimal | None
    normalized_concentration_unit: str | None


def _to_decimal(text: str | None) -> Decimal | None:
    if not text:
        return None
    try:
        return Decimal(text.strip())
    except InvalidOperation:
        return None


def parse_strength_expression(raw: str | None) -> ParsedStrength:
    """Parse raw strength or concentration without discarding original structure."""
    if not raw or not raw.strip():
        return ParsedStrength(
            raw_text="",
            raw_value=None,
            raw_unit=None,
            denominator_value=None,
            denominator_unit=None,
            is_concentration=False,
            strength_basis="unknown",
            verification_status="missing",
        )

    cleaned = " ".join(raw.strip().split())
    conc_match = _CONCENTRATION_RE.match(cleaned)
    if conc_match:
        num_val = _to_decimal(conc_match.group("num_val"))
        num_spec = lookup_unit(conc_match.group("num_unit"))
        den_val = _to_decimal(conc_match.group("den_val") or "1")
        den_spec = lookup_unit(conc_match.group("den_unit"))
        if num_val is not None and num_spec is not None and den_val is not None and den_val > 0 and den_spec is not None:
            return ParsedStrength(
                raw_text=cleaned,
                raw_value=num_val,
                raw_unit=num_spec.canonical_symbol,
                denominator_value=den_val,
                denominator_unit=den_spec.canonical_symbol,
                is_concentration=True,
                strength_basis="per_volume" if den_spec.dimension == "volume" else "per_unit",
                verification_status="provisional",
            )
        return ParsedStrength(
            raw_text=cleaned,
            raw_value=num_val,
            raw_unit=conc_match.group("num_unit"),
            denominator_value=den_val,
            denominator_unit=conc_match.group("den_unit"),
            is_concentration=True,
            strength_basis="unknown",
            verification_status="unsupported",
        )

    simple_match = _SIMPLE_STRENGTH_RE.match(cleaned)
    if simple_match:
        val = _to_decimal(simple_match.group("val"))
        spec = lookup_unit(simple_match.group("unit"))
        if val is not None and spec is not None:
            return ParsedStrength(
                raw_text=cleaned,
                raw_value=val,
                raw_unit=spec.canonical_symbol,
                denominator_value=None,
                denominator_unit=None,
                is_concentration=False,
                strength_basis="ratio" if spec.dimension == "ratio" else "per_unit",
                verification_status="provisional",
            )

    return ParsedStrength(
        raw_text=cleaned,
        raw_value=None,
        raw_unit=None,
        denominator_value=None,
        denominator_unit=None,
        is_concentration=False,
        strength_basis="unknown",
        verification_status="unsupported",
    )


def normalize_strength(parsed: ParsedStrength) -> NormalizedStrength:
    """Deterministically normalize supported units while preserving denominator structure."""
    if parsed.raw_value is None or parsed.raw_unit is None:
        return NormalizedStrength(parsed, None, None, None, None)

    spec = lookup_unit(parsed.raw_unit)
    if spec is None:
        return NormalizedStrength(parsed, None, None, None, None)

    norm_val = convert_unit(parsed.raw_value, spec.canonical_symbol, spec.base_unit)
    norm_unit = spec.base_unit

    if not parsed.is_concentration or parsed.denominator_value is None or parsed.denominator_unit is None:
        return NormalizedStrength(parsed, norm_val, norm_unit, None, None)

    den_spec = lookup_unit(parsed.denominator_unit)
    if den_spec is None or parsed.denominator_value <= 0:
        return NormalizedStrength(parsed, norm_val, norm_unit, None, None)

    den_norm_val = convert_unit(parsed.denominator_value, den_spec.canonical_symbol, den_spec.base_unit)
    conc_val = (norm_val / den_norm_val).quantize(Decimal("0.000001")).normalize()
    conc_unit = f"{norm_unit}/{den_spec.base_unit}"
    return NormalizedStrength(
        parsed=parsed,
        normalized_value=norm_val,
        normalized_unit=norm_unit,
        normalized_concentration_value=conc_val,
        normalized_concentration_unit=conc_unit,
    )
