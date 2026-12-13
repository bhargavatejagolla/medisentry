from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re

import pandas as pd


def norm_key(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


@dataclass(frozen=True, slots=True)
class DrugRefEntry:
    drug_id: str
    generic_name: str
    drug_class: str
    therapeutic_group: str
    duplicate_group: str
    common_brands: tuple[str, ...]
    pregnancy_category: str


@dataclass(frozen=True, slots=True)
class ComboBrandEntry:
    brand_name: str
    strength_label: str
    generic_components: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class InteractionEntry:
    drug_a: str
    drug_b: str
    severity: str
    mechanism_effect: str
    recommended_action: str


@dataclass(frozen=True, slots=True)
class RenalRuleEntry:
    generic_name: str
    egfr_below: int
    severity: str
    recommended_action: str


@dataclass(frozen=True, slots=True)
class DuplicateGroupEntry:
    duplicate_group: str
    group_name: str
    severity: str
    recommended_action: str
    member_generics: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ContraindicationEntry:
    condition_id: str
    condition_name: str
    generic_name: str
    severity: str
    reason: str
    recommended_action: str


@dataclass(frozen=True, slots=True)
class ConditionDef:
    condition_id: str
    condition_name: str
    kind: str  # diagnosis | pregnancy_field | allergy
    description: str
    example_terms: tuple[str, ...]


@dataclass
class H4Reference:
    drugs: dict[str, DrugRefEntry] = field(default_factory=dict)
    combos: list[ComboBrandEntry] = field(default_factory=list)
    interactions: dict[tuple[str, str], InteractionEntry] = field(default_factory=dict)
    renal_rules: dict[str, list[RenalRuleEntry]] = field(default_factory=dict)
    duplicate_groups: dict[str, DuplicateGroupEntry] = field(default_factory=dict)
    contraindications: dict[str, list[ContraindicationEntry]] = field(default_factory=dict)
    conditions: dict[str, ConditionDef] = field(default_factory=dict)


def load_h4_reference(data_dir: Path) -> H4Reference:
    ref = H4Reference()

    df_drugs = pd.read_csv(data_dir / "drug_reference.csv", keep_default_na=False)
    for row in df_drugs.itertuples(index=False):
        brands = tuple(b.strip() for b in str(row.common_brands).split(";") if b.strip())
        g = str(row.generic_name).strip().lower()
        ref.drugs[g] = DrugRefEntry(
            drug_id=str(row.drug_id).strip(),
            generic_name=g,
            drug_class=str(row.drug_class).strip(),
            therapeutic_group=str(row.therapeutic_group).strip(),
            duplicate_group=str(row.duplicate_group).strip(),
            common_brands=brands,
            pregnancy_category=str(row.pregnancy_category).strip().upper(),
        )

    df_combos = pd.read_csv(data_dir / "combination_brands.csv", keep_default_na=False)
    for row in df_combos.itertuples(index=False):
        comps = tuple(sorted(c.strip().lower() for c in str(row.generic_components).split(";") if c.strip()))
        ref.combos.append(
            ComboBrandEntry(
                brand_name=str(row.brand_name).strip(),
                strength_label=str(row.strength_label).strip(),
                generic_components=comps,
            )
        )

    df_ix = pd.read_csv(data_dir / "interactions.csv", keep_default_na=False)
    for row in df_ix.itertuples(index=False):
        a, b = sorted((str(row.drug_a).strip().lower(), str(row.drug_b).strip().lower()))
        ref.interactions[(a, b)] = InteractionEntry(
            drug_a=a,
            drug_b=b,
            severity=str(row.severity).strip().lower(),
            mechanism_effect=str(row.mechanism_effect).strip(),
            recommended_action=str(row.recommended_action).strip(),
        )

    df_renal = pd.read_csv(data_dir / "renal_rules.csv", keep_default_na=False)
    for row in df_renal.itertuples(index=False):
        g = str(row.generic_name).strip().lower()
        ref.renal_rules.setdefault(g, []).append(
            RenalRuleEntry(
                generic_name=g,
                egfr_below=int(row.egfr_below),
                severity=str(row.severity).strip().lower(),
                recommended_action=str(row.recommended_action).strip(),
            )
        )
    for rules in ref.renal_rules.values():
        rules.sort(key=lambda r: r.egfr_below)

    df_dup = pd.read_csv(data_dir / "duplicate_therapy_groups.csv", keep_default_na=False)
    for row in df_dup.itertuples(index=False):
        dg = str(row.duplicate_group).strip()
        ref.duplicate_groups[dg] = DuplicateGroupEntry(
            duplicate_group=dg,
            group_name=str(row.group_name).strip(),
            severity=str(row.severity).strip().lower(),
            recommended_action=str(row.recommended_action).strip(),
            member_generics=tuple(m.strip().lower() for m in str(row.member_generics).split(";") if m.strip()),
        )

    df_ci = pd.read_csv(data_dir / "drug_disease_contraindications.csv", keep_default_na=False)
    for row in df_ci.itertuples(index=False):
        g = str(row.generic_name).strip().lower()
        ref.contraindications.setdefault(g, []).append(
            ContraindicationEntry(
                condition_id=str(row.condition_id).strip(),
                condition_name=str(row.condition_name).strip(),
                generic_name=g,
                severity=str(row.severity).strip().lower(),
                reason=str(row.reason).strip(),
                recommended_action=str(row.recommended_action).strip(),
            )
        )

    df_cond = pd.read_csv(data_dir / "conditions.csv", keep_default_na=False)
    for row in df_cond.itertuples(index=False):
        cid = str(row.condition_id).strip()
        ref.conditions[cid] = ConditionDef(
            condition_id=cid,
            condition_name=str(row.condition_name).strip(),
            kind=str(row.kind).strip(),
            description=str(row.description).strip(),
            example_terms=tuple(t.strip().lower() for t in str(row.example_terms).split(";") if t.strip()),
        )

    return ref
