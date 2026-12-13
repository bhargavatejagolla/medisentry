from __future__ import annotations

import csv
import hashlib
from pathlib import Path
import re

from .base import AdapterFetchResult, ParsedIngredient, StagedReferenceRecord

_COMP_RE = re.compile(r"^(?P<name>.+?)\s*\((?P<strength>[^)]+)\)\s*$")
_FORM_KEYWORDS: tuple[tuple[str, str, str | None], ...] = (
    ("tablet", "Tablet", "Oral"),
    ("capsule", "Capsule", "Oral"),
    ("syrup", "Syrup", "Oral"),
    ("suspension", "Suspension", "Oral"),
    ("injection", "Injection", "Parenteral"),
    ("drop", "Drops", None),
    ("cream", "Cream", "Topical"),
    ("ointment", "Ointment", "Topical"),
    ("gel", "Gel", "Topical"),
    ("inhaler", "Inhaler", "Inhalation"),
    ("powder", "Powder", None),
    ("solution", "Solution", None),
)


def parse_composition_entry(raw_value: str | None) -> ParsedIngredient | None:
    """Parse entries like 'Amoxycillin  (500mg) ' into canonical name and strength."""
    if not raw_value:
        return None
    cleaned = " ".join(raw_value.split()).strip()
    if not cleaned:
        return None

    match = _COMP_RE.match(cleaned)
    if match:
        name = " ".join(match.group("name").split()).strip(" +,-")
        strength = " ".join(match.group("strength").split()).strip()
        if not name:
            return None
        return ParsedIngredient(
            raw_text=cleaned,
            canonical_name=name,
            strength_text=strength or None,
        )

    return ParsedIngredient(raw_text=cleaned, canonical_name=cleaned, strength_text=None)


def _infer_form_and_route(pack_label: str | None, product_name: str) -> tuple[str | None, str | None]:
    haystack = f"{pack_label or ''} {product_name}".lower()
    for kw, form, route in _FORM_KEYWORDS:
        if kw in haystack:
            return form, route
    return None, None


def _parse_bool(raw: str | None) -> bool:
    return (raw or "").strip().lower() in {"true", "1", "yes", "y"}


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


class AZIndiaCSVAdapter:
    """Streaming adapter for the A-Z Medicine Dataset of India CSV (CC BY-SA 4.0)."""

    source_name = "india_az_csv"
    license_name = "CC BY-SA 4.0"
    attribution_note = (
        "Source: A-Z Medicine Dataset of India (Kaggle / Shudhanshu Singh, CC BY-SA 4.0). "
        "Retail price and discontinued status reflect dataset snapshot only."
    )

    def __init__(
        self,
        csv_path: str | Path,
        *,
        source_release: str | None = "az-india-v1",
        offset: int = 0,
    ) -> None:
        self.csv_path = Path(csv_path)
        self.source_release = source_release
        self.offset = max(0, offset)

    def fetch_records(self, *, limit: int | None = None) -> AdapterFetchResult:
        if not self.csv_path.exists():
            raise FileNotFoundError(f"CSV dataset not found: {self.csv_path}")

        checksum = _sha256_file(self.csv_path)
        records: list[StagedReferenceRecord] = []
        warnings: list[str] = []

        with self.csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            for idx, row in enumerate(reader, start=1):
                if idx <= self.offset:
                    continue
                if limit is not None and len(records) >= limit:
                    break

                source_record_id = (row.get("id") or "").strip()
                product_name = " ".join((row.get("name") or "").split()).strip()
                manufacturer = " ".join((row.get("manufacturer_name") or "").split()).strip() or None
                pack_label = " ".join((row.get("pack_size_label") or "").split()).strip() or None
                price_raw = (row.get("price(₹)") or row.get("price") or "").strip() or None
                is_discontinued = _parse_bool(row.get("Is_discontinued"))

                parsed_ingredients: list[ParsedIngredient] = []
                for col in ("short_composition1", "short_composition2"):
                    parsed = parse_composition_entry(row.get(col))
                    if parsed is not None:
                        parsed_ingredients.append(parsed)

                dosage_form, route = _infer_form_and_route(pack_label, product_name)
                records.append(
                    StagedReferenceRecord(
                        row_number=idx,
                        source_name=self.source_name,
                        source_record_id=source_record_id or f"row-{idx}",
                        product_name=product_name,
                        ingredients=tuple(parsed_ingredients),
                        raw_payload=dict(row),
                        manufacturer_name=manufacturer,
                        dosage_form=dosage_form,
                        route=route,
                        packaging_description=pack_label,
                        price_inr=price_raw,
                        is_discontinued=is_discontinued,
                        is_brand=True,
                        source_release=self.source_release,
                        license_name=self.license_name,
                        attribution_note=self.attribution_note,
                    )
                )

        return AdapterFetchResult(
            source_name=self.source_name,
            source_release=self.source_release,
            source_uri=str(self.csv_path),
            license_name=self.license_name,
            checksum_sha256=checksum,
            records=records,
            warnings=warnings,
        )
