"""Reference data loader.

This is the ADAPTER. When real HC-04 files arrive, only this file changes.
The engine above never sees file formats — only the Pydantic schemas.
"""
from __future__ import annotations

import csv
from pathlib import Path

from .enums import Severity
from .schemas import (
    ContraindicationRule,
    InteractionRule,
    MedicationReference,
    RenalRule,
)


class ReferenceData:
    def __init__(self) -> None:
        self.version: str = "v1"
        self.medications: dict[str, MedicationReference] = {}
        self.interactions: dict[tuple[str, str], list[InteractionRule]] = {}
        self.renal_rules: dict[str, list[RenalRule]] = {}
        self.contraindication_rules: dict[str, list[ContraindicationRule]] = {}
        # Fast lookup indexes built from medications
        self.generic_index: dict[str, str] = {}  # lower generic_name -> med_id
        self.brand_index: dict[str, str] = {}  # lower brand -> med_id
        self.alias_index: dict[str, list[str]] = {}  # normalized verified alias -> [med_id, ...]
        self.generic_names: list[str] = []  # for fuzzy search
        self.brand_names: list[str] = []  # for fuzzy search

    def register_verified_alias(self, normalized_alias: str, med_id: str) -> None:
        key = normalized_alias.strip().lower()
        if not key or med_id not in self.medications:
            return
        targets = self.alias_index.setdefault(key, [])
        if med_id not in targets:
            targets.append(med_id)

    def build_indexes(self) -> None:
        self.generic_index.clear()
        self.brand_index.clear()
        self.generic_names.clear()
        self.brand_names.clear()
        for med_id, med in self.medications.items():
            g = med.generic_name.lower().strip()
            if g:
                self.generic_index[g] = med_id
                self.generic_names.append(g)
            for brand in med.brands:
                b = brand.lower().strip()
                if b:
                    self.brand_index[b] = med_id
                    self.brand_names.append(b)


def _safe_severity(value: str) -> Severity:
    v = value.strip().lower()
    try:
        return Severity(v)
    except ValueError:
        # Unknown severities in the reference default to review_recommended
        # — never fabricate a higher one
        return Severity.REVIEW_RECOMMENDED


def _parse_bool(value: str) -> bool:
    return value.strip().lower() in {"true", "1", "yes", "y"}


def _parse_brands(value: str) -> list[str]:
    if not value:
        return []
    for sep in (";", "|"):
        if sep in value:
            return [b.strip() for b in value.split(sep) if b.strip()]
    return [b.strip() for b in value.split(",") if b.strip()]


def load_reference(data_dir: Path) -> ReferenceData:
    """Load reference from CSV files in data_dir.

    Expected files (adjust column names here when real HC-04 files arrive):
      - medications.csv
      - interactions.csv
      - renal_rules.csv            (optional)
      - contraindication_rules.csv (optional)
    """
    ref = ReferenceData()
    data_dir = Path(data_dir)

    # ----- medications -----
    meds_path = data_dir / "medications.csv"
    if meds_path.exists():
        with meds_path.open(newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                med = MedicationReference(
                    med_id=row["med_id"].strip(),
                    generic_name=row["generic_name"].strip(),
                    drug_class=(row.get("drug_class") or "").strip() or None,
                    brands=_parse_brands(row.get("brands", "")),
                    renal_adjustment_flag=_parse_bool(
                        row.get("renal_adjustment_flag", "false")
                    ),
                    pregnancy_category=(
                        row.get("pregnancy_category") or ""
                    ).strip()
                    or None,
                )
                ref.medications[med.med_id] = med

    # ----- interactions -----
    inter_path = data_dir / "interactions.csv"
    if inter_path.exists():
        with inter_path.open(newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                inter_rule = InteractionRule(
                    rule_id=row["rule_id"].strip(),
                    med_a_id=row["med_a_id"].strip(),
                    med_b_id=row["med_b_id"].strip(),
                    severity=_safe_severity(row["severity"]),
                    reference_version=row.get("reference_version", ref.version),
                    description=(row.get("description") or "").strip() or None,
                    suggested_action=(row.get("suggested_action") or "").strip()
                    or None,
                )
                a_id, b_id = sorted((inter_rule.med_a_id, inter_rule.med_b_id))
                ref.interactions.setdefault((a_id, b_id), []).append(inter_rule)

    # ----- renal rules -----
    renal_path = data_dir / "renal_rules.csv"
    if renal_path.exists():
        with renal_path.open(newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                renal_rule = RenalRule(
                    rule_id=row["rule_id"].strip(),
                    med_id=row["med_id"].strip(),
                    egfr_threshold=float(row["egfr_threshold"]),
                    severity=_safe_severity(row["severity"]),
                    reference_version=row.get("reference_version", ref.version),
                    suggested_action=(row.get("suggested_action") or "").strip()
                    or None,
                )
                ref.renal_rules.setdefault(renal_rule.med_id, []).append(renal_rule)

    # ----- contraindication rules -----
    contra_path = data_dir / "contraindication_rules.csv"
    if contra_path.exists():
        with contra_path.open(newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                contra_rule = ContraindicationRule(
                    rule_id=row["rule_id"].strip(),
                    med_id=row["med_id"].strip(),
                    condition=row["condition"].strip(),
                    severity=_safe_severity(row["severity"]),
                    reference_version=row.get("reference_version", ref.version),
                    suggested_action=(row.get("suggested_action") or "").strip()
                    or None,
                )
                ref.contraindication_rules.setdefault(
                    contra_rule.med_id, []
                ).append(contra_rule)

    ref.build_indexes()
    return ref
