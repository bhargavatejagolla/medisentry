from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal


class UnsupportedUnitConversionError(ValueError):
    """Raised when converting across incompatible dimensions (e.g. IU -> mg)."""


@dataclass(frozen=True, slots=True)
class UnitSpec:
    code: str
    canonical_symbol: str
    dimension: str  # mass | volume | activity | ratio | electrolyte | count
    base_unit: str
    to_base_factor: Decimal | None
    synonyms: tuple[str, ...] = ()


UNIT_REGISTRY: dict[str, UnitSpec] = {
    "mcg": UnitSpec("mcg", "mcg", "mass", "mg", Decimal("0.001"), ("ug", "µg", "microgram", "micrograms")),
    "mg": UnitSpec("mg", "mg", "mass", "mg", Decimal("1"), ("milligram", "milligrams")),
    "g": UnitSpec("g", "g", "mass", "mg", Decimal("1000"), ("gm", "gram", "grams")),
    "kg": UnitSpec("kg", "kg", "mass", "mg", Decimal("1000000"), ("kilogram", "kilograms")),
    "ml": UnitSpec("ml", "mL", "volume", "mL", Decimal("1"), ("mL", "milliliter", "millilitre", "cc")),
    "l": UnitSpec("l", "L", "volume", "mL", Decimal("1000"), ("L", "liter", "litre")),
    "iu": UnitSpec("iu", "IU", "activity", "IU", Decimal("1"), ("IU", "i.u.", "international unit", "international units")),
    "units": UnitSpec("units", "units", "activity", "units", Decimal("1"), ("unit", "u")),
    "%": UnitSpec("%", "%", "ratio", "%", Decimal("1"), ("percent", "% w/v", "% w/w", "% v/v")),
    "meq": UnitSpec("meq", "mEq", "electrolyte", "mEq", Decimal("1"), ("mEq",)),
    "mmol": UnitSpec("mmol", "mmol", "electrolyte", "mmol", Decimal("1"), ("mmol",)),
}

_SYNONYM_TO_CODE: dict[str, str] = {}
for _code, _spec in UNIT_REGISTRY.items():
    _SYNONYM_TO_CODE[_code.lower()] = _code
    _SYNONYM_TO_CODE[_spec.canonical_symbol.lower()] = _code
    for _syn in _spec.synonyms:
        _SYNONYM_TO_CODE[_syn.lower()] = _code


def lookup_unit(raw_unit: str | None) -> UnitSpec | None:
    if not raw_unit:
        return None
    cleaned = " ".join(raw_unit.strip().lower().split())
    code = _SYNONYM_TO_CODE.get(cleaned)
    return UNIT_REGISTRY[code] if code else None


def convert_unit(value: Decimal, from_unit: str, to_unit: str) -> Decimal:
    """Deterministically convert compatible dimensional units; never convert IU <-> mg."""
    src = lookup_unit(from_unit)
    dst = lookup_unit(to_unit)
    if src is None or dst is None:
        raise UnsupportedUnitConversionError(f"Unsupported unit conversion: {from_unit!r} -> {to_unit!r}")
    if src.dimension != dst.dimension or src.base_unit != dst.base_unit:
        raise UnsupportedUnitConversionError(
            f"Cannot convert across incompatible dimensions: {src.canonical_symbol} ({src.dimension}) -> {dst.canonical_symbol} ({dst.dimension})"
        )
    if src.to_base_factor is None or dst.to_base_factor is None:
        raise UnsupportedUnitConversionError(f"No deterministic conversion factor for {from_unit!r} -> {to_unit!r}")
    base_val = value * src.to_base_factor
    return (base_val / dst.to_base_factor).normalize()
