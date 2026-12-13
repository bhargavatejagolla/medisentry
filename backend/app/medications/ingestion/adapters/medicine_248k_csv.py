from __future__ import annotations

from dataclasses import dataclass
import csv
import hashlib
from pathlib import Path

from app.engine.normalizer import normalize_name


def _clean_text(value: str | None) -> str | None:
    if not value:
        return None
    cleaned = " ".join(value.split()).strip()
    if not cleaned or cleaned.upper() == "NA":
        return None
    return cleaned


def _parse_habit_forming(value: str | None) -> bool | None:
    cleaned = _clean_text(value)
    if cleaned is None:
        return None
    low = cleaned.lower()
    if low in {"yes", "true", "1"}:
        return True
    if low in {"no", "false", "0"}:
        return False
    return None


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


@dataclass(frozen=True, slots=True)
class Supplementary248KRecord:
    """Structured supplementary record parsed from medicine_dataset.csv."""

    row_number: int
    source_record_id: str
    raw_name: str
    normalized_name: str
    substitutes: tuple[str, ...]
    side_effects: tuple[str, ...]
    uses: tuple[str, ...]
    chemical_class: str | None
    therapeutic_class: str | None
    action_class: str | None
    habit_forming: bool | None


@dataclass(frozen=True, slots=True)
class Supplementary248KFetchResult:
    source_name: str
    source_uri: str
    checksum_sha256: str
    records: list[Supplementary248KRecord]


class Medicine248KCSVAdapter:
    """Streaming adapter for the 248K supplementary medicine dataset."""

    source_name = "medicine_248k_csv"

    def __init__(self, csv_path: str | Path, *, offset: int = 0) -> None:
        self.csv_path = Path(csv_path)
        self.offset = max(0, offset)

    def fetch_records(self, *, limit: int | None = None) -> Supplementary248KFetchResult:
        if not self.csv_path.exists():
            raise FileNotFoundError(f"248K CSV dataset not found: {self.csv_path}")

        checksum = _sha256_file(self.csv_path)
        records: list[Supplementary248KRecord] = []

        with self.csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            for idx, row in enumerate(reader, start=1):
                if idx <= self.offset:
                    continue
                if limit is not None and len(records) >= limit:
                    break

                raw_id = _clean_text(row.get("id")) or f"row-{idx}"
                raw_name = _clean_text(row.get("name"))
                if not raw_name:
                    continue

                substitutes = tuple(
                    val
                    for i in range(5)
                    if (val := _clean_text(row.get(f"substitute{i}"))) is not None
                )
                side_effects = tuple(
                    val
                    for i in range(42)
                    if (val := _clean_text(row.get(f"sideEffect{i}"))) is not None
                )
                uses = tuple(
                    val
                    for i in range(5)
                    if (val := _clean_text(row.get(f"use{i}"))) is not None
                )

                norm = normalize_name(raw_name) or raw_name.lower()
                records.append(
                    Supplementary248KRecord(
                        row_number=idx,
                        source_record_id=raw_id,
                        raw_name=raw_name[:255],
                        normalized_name=norm[:255],
                        substitutes=substitutes,
                        side_effects=side_effects,
                        uses=uses,
                        chemical_class=_clean_text(row.get("Chemical Class")),
                        therapeutic_class=_clean_text(row.get("Therapeutic Class")),
                        action_class=_clean_text(row.get("Action Class")),
                        habit_forming=_parse_habit_forming(row.get("Habit Forming")),
                    )
                )

        return Supplementary248KFetchResult(
            source_name=self.source_name,
            source_uri=str(self.csv_path),
            checksum_sha256=checksum,
            records=records,
        )
