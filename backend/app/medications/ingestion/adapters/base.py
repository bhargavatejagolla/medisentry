from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
from typing import Any, Protocol


@dataclass(frozen=True, slots=True)
class ParsedIngredient:
    """Normalized active ingredient extracted from a source record."""

    raw_text: str
    canonical_name: str
    strength_text: str | None = None
    terminology_system: str | None = None
    terminology_code: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "raw_text": self.raw_text,
            "canonical_name": self.canonical_name,
            "strength_text": self.strength_text,
            "terminology_system": self.terminology_system,
            "terminology_code": self.terminology_code,
        }


@dataclass(frozen=True, slots=True)
class TerminologyClaim:
    """External terminology identifier claimed by a source record."""

    terminology_system: str
    terminology_code: str
    target_scope: str = "product"  # ingredient | concept | product
    display: str | None = None
    term_type: str | None = None
    mapping_method: str = "source_import"

    def to_dict(self) -> dict[str, Any]:
        return {
            "terminology_system": self.terminology_system,
            "terminology_code": self.terminology_code,
            "target_scope": self.target_scope,
            "display": self.display,
            "term_type": self.term_type,
            "mapping_method": self.mapping_method,
        }


@dataclass(frozen=True, slots=True)
class StagedReferenceRecord:
    """Canonical staging DTO produced by every bulk/targeted ingestion adapter."""

    row_number: int
    source_name: str
    source_record_id: str
    product_name: str
    ingredients: tuple[ParsedIngredient, ...]
    raw_payload: dict[str, Any]
    manufacturer_name: str | None = None
    dosage_form: str | None = None
    route: str | None = None
    packaging_description: str | None = None
    price_inr: str | None = None
    is_discontinued: bool = False
    is_brand: bool = True
    source_url: str | None = None
    source_release: str | None = None
    license_name: str | None = None
    attribution_note: str | None = None
    terminology_claims: tuple[TerminologyClaim, ...] = ()

    def stable_concept_key(self) -> str:
        """Deterministic key for deduplicating concepts within a catalogue version."""
        parts = sorted(
            f"{ing.canonical_name.strip().lower()}|{(ing.strength_text or '').strip().lower()}"
            for ing in self.ingredients
        )
        form = (self.dosage_form or "").strip().lower()
        route = (self.route or "").strip().lower()
        return "::".join(["+".join(parts), form, route])

    def normalized_dict(self) -> dict[str, Any]:
        return {
            "source_name": self.source_name,
            "source_record_id": self.source_record_id,
            "product_name": self.product_name,
            "manufacturer_name": self.manufacturer_name,
            "dosage_form": self.dosage_form,
            "route": self.route,
            "packaging_description": self.packaging_description,
            "price_inr": self.price_inr,
            "is_discontinued": self.is_discontinued,
            "is_brand": self.is_brand,
            "stable_concept_key": self.stable_concept_key(),
            "ingredients": [ing.to_dict() for ing in self.ingredients],
            "terminology_claims": [c.to_dict() for c in self.terminology_claims],
            "attribution_note": self.attribution_note,
        }

    def checksum(self) -> str:
        encoded = json.dumps(self.normalized_dict(), sort_keys=True, ensure_ascii=False).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()


@dataclass(frozen=True, slots=True)
class AdapterFetchResult:
    """Output returned by a ReferenceSourceAdapter before staging."""

    source_name: str
    source_release: str | None
    source_uri: str | None
    license_name: str | None
    checksum_sha256: str | None
    records: list[StagedReferenceRecord]
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class ExternalLookupItem:
    """Ephemeral lookup result from a live-only API (e.g., DrugSetu)."""

    source_name: str
    source_record_id: str | None
    brand_name: str | None
    generic_name: str | None
    salt_composition: str | None
    manufacturer_name: str | None
    pack_size: str | None
    price_inr: str | None
    raw_payload: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class LiveLookupResult:
    """Response wrapper for live-only lookup adapters with graceful degradation."""

    source_name: str
    query: str
    available: bool
    items: list[ExternalLookupItem] = field(default_factory=list)
    error_message: str | None = None
    disclaimer: str = "Live external lookup only; not persisted as canonical catalogue truth."


class ReferenceSourceAdapter(Protocol):
    """Protocol for adapters that stage reference records for draft catalogue import."""

    source_name: str

    def fetch_records(self, *, limit: int | None = None) -> AdapterFetchResult: ...


class LiveLookupAdapter(Protocol):
    """Protocol for live-only lookup adapters (no bulk PostgreSQL replication)."""

    source_name: str

    def search(self, query: str, *, search_type: str = "all", limit: int = 10) -> LiveLookupResult: ...
