from .product_comparator import (
    AttributeConflictReport,
    IngredientStrengthSpec,
    ProductComparisonResult,
    ProductSnapshot,
    compare_products,
    detect_attribute_conflicts,
    record_attribute_evidence,
)
from .strength_parser import (
    NormalizedStrength,
    ParsedStrength,
    normalize_strength,
    parse_strength_expression,
)
from .terminology_terms import (
    DOSAGE_FORM_SPECS,
    RELEASE_SPECS,
    ROUTE_SPECS,
    ResolvedTerm,
    resolve_dosage_form,
    resolve_release_characteristic,
    resolve_route,
    seed_attribute_terminology,
)
from .unit_registry import UNIT_REGISTRY, UnitSpec, UnsupportedUnitConversionError, convert_unit

__all__ = [
    "AttributeConflictReport",
    "DOSAGE_FORM_SPECS",
    "IngredientStrengthSpec",
    "NormalizedStrength",
    "ParsedStrength",
    "ProductComparisonResult",
    "ProductSnapshot",
    "RELEASE_SPECS",
    "ROUTE_SPECS",
    "ResolvedTerm",
    "UNIT_REGISTRY",
    "UnitSpec",
    "UnsupportedUnitConversionError",
    "compare_products",
    "convert_unit",
    "detect_attribute_conflicts",
    "normalize_strength",
    "parse_strength_expression",
    "record_attribute_evidence",
    "resolve_dosage_form",
    "resolve_release_characteristic",
    "resolve_route",
    "seed_attribute_terminology",
]
