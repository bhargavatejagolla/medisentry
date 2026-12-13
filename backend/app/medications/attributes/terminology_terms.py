from __future__ import annotations

from dataclasses import dataclass
import json
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.medication import (
    DosageFormTermRow,
    ReleaseCharacteristicTermRow,
    RouteTermRow,
)


@dataclass(frozen=True, slots=True)
class ControlledTermSpec:
    code: str
    canonical_name: str
    synonyms: tuple[str, ...]
    parent_code: str | None = None


DOSAGE_FORM_SPECS: dict[str, ControlledTermSpec] = {
    "tablet": ControlledTermSpec("tablet", "Tablet", ("tab", "tabs", "tablets", "oral tablet")),
    "capsule": ControlledTermSpec("capsule", "Capsule", ("cap", "caps", "capsules", "oral capsule")),
    "oral_solution": ControlledTermSpec("oral_solution", "Oral solution", ("solution", "syrup", "oral syrup", "syr", "elixir")),
    "oral_suspension": ControlledTermSpec("oral_suspension", "Oral suspension", ("suspension", "susp", "dry syrup")),
    "injection": ControlledTermSpec("injection", "Injection", ("inj", "injectable", "vial", "ampoule")),
    "cream": ControlledTermSpec("cream", "Cream", ("topical cream",)),
    "ointment": ControlledTermSpec("ointment", "Ointment", ("oint",)),
    "gel": ControlledTermSpec("gel", "Gel", ("topical gel",)),
    "drops": ControlledTermSpec("drops", "Drops", ("drop", "eye drops", "ear drops", "nasal drops")),
    "powder": ControlledTermSpec("powder", "Powder", ("sachet", "granules")),
    "inhalation": ControlledTermSpec("inhalation", "Inhalation preparation", ("inhaler", "mdi", "dpi", "nebuliser", "rotacap")),
    "suppository": ControlledTermSpec("suppository", "Suppository", ("supp",)),
}

ROUTE_SPECS: dict[str, ControlledTermSpec] = {
    "oral": ControlledTermSpec("oral", "Oral", ("po", "by mouth", "orally")),
    "intravenous": ControlledTermSpec("intravenous", "Intravenous", ("iv", "i.v.")),
    "intramuscular": ControlledTermSpec("intramuscular", "Intramuscular", ("im", "i.m.")),
    "subcutaneous": ControlledTermSpec("subcutaneous", "Subcutaneous", ("sc", "subcut", "s.c.")),
    "parenteral": ControlledTermSpec("parenteral", "Parenteral", ("injection", "parenteral")),
    "topical": ControlledTermSpec("topical", "Topical", ("external", "cutaneous", "skin")),
    "inhalation": ControlledTermSpec("inhalation", "Inhalation", ("inhaled", "inhaler", "respiratory")),
    "ophthalmic": ControlledTermSpec("ophthalmic", "Ophthalmic", ("eye", "ocular")),
    "otic": ControlledTermSpec("otic", "Otic", ("ear", "aural")),
    "rectal": ControlledTermSpec("rectal", "Rectal", ("pr", "rectally")),
    "nasal": ControlledTermSpec("nasal", "Nasal", ("intranasal", "nose")),
}

RELEASE_SPECS: dict[str, ControlledTermSpec] = {
    "immediate_release": ControlledTermSpec("immediate_release", "Immediate release", ("ir", "immediate release")),
    "extended_release": ControlledTermSpec("extended_release", "Extended release", ("er", "xr", "xl", "extended release")),
    "sustained_release": ControlledTermSpec("sustained_release", "Sustained release", ("sr", "sustained release")),
    "controlled_release": ControlledTermSpec("controlled_release", "Controlled release", ("cr", "controlled release")),
    "delayed_release": ControlledTermSpec("delayed_release", "Delayed release", ("dr", "delayed release")),
    "enteric_coated": ControlledTermSpec("enteric_coated", "Enteric coated", ("ec", "enteric coated", "gastro-resistant")),
    "modified_release": ControlledTermSpec("modified_release", "Modified release", ("mr", "modified release")),
    "unknown": ControlledTermSpec("unknown", "Unknown", ()),
}


@dataclass(frozen=True, slots=True)
class ResolvedTerm:
    code: str
    canonical_name: str
    mapping_method: str  # source_asserted | inferred_keyword | unspecified
    verification_status: str  # provisional | verified | missing | unsupported


def _match_controlled_term(raw: str | None, specs: dict[str, ControlledTermSpec]) -> ControlledTermSpec | None:
    if not raw or not raw.strip():
        return None
    cleaned = " ".join(raw.strip().lower().split())
    if cleaned in specs:
        return specs[cleaned]
    for spec in specs.values():
        if cleaned == spec.canonical_name.lower() or cleaned in spec.synonyms:
            return spec
    return None


def resolve_dosage_form(
    raw: str | None, *, inferred: bool = False
) -> ResolvedTerm:
    spec = _match_controlled_term(raw, DOSAGE_FORM_SPECS)
    if spec is not None:
        return ResolvedTerm(
            code=spec.code,
            canonical_name=spec.canonical_name,
            mapping_method="inferred_keyword" if inferred else "source_asserted",
            verification_status="provisional",
        )
    if not raw or not raw.strip():
        return ResolvedTerm("unknown", "Unknown", "unspecified", "missing")
    return ResolvedTerm("unsupported", raw.strip(), "source_asserted", "unsupported")


def resolve_route(raw: str | None, *, inferred: bool = False) -> ResolvedTerm:
    spec = _match_controlled_term(raw, ROUTE_SPECS)
    if spec is not None:
        return ResolvedTerm(
            code=spec.code,
            canonical_name=spec.canonical_name,
            mapping_method="inferred_keyword" if inferred else "source_asserted",
            verification_status="provisional",
        )
    if not raw or not raw.strip():
        return ResolvedTerm("unknown", "Unknown", "unspecified", "missing")
    return ResolvedTerm("unsupported", raw.strip(), "source_asserted", "unsupported")


def resolve_release_characteristic(raw: str | None, *, product_name_tokens: str | None = None) -> ResolvedTerm:
    """Explicitly resolve release mechanism; never defaults unspecified to immediate_release."""
    spec = _match_controlled_term(raw, RELEASE_SPECS)
    if spec is not None and spec.code != "unknown":
        return ResolvedTerm(spec.code, spec.canonical_name, "source_asserted", "provisional")

    if product_name_tokens:
        tokens = {t.strip(".,()[]").lower() for t in product_name_tokens.split()}
        for candidate in RELEASE_SPECS.values():
            if candidate.code == "unknown":
                continue
            if any(syn in tokens for syn in candidate.synonyms if len(syn) <= 3):
                return ResolvedTerm(
                    candidate.code, candidate.canonical_name, "inferred_keyword", "provisional"
                )

    return ResolvedTerm("unknown", "Unknown", "unspecified", "missing")


def seed_attribute_terminology(
    db: Session,
) -> tuple[dict[str, DosageFormTermRow], dict[str, RouteTermRow], dict[str, ReleaseCharacteristicTermRow]]:
    """Idempotently seed controlled dosage form, route, and release tables."""
    df_existing = {r.code: r for r in db.scalars(select(DosageFormTermRow)).all()}
    for spec in DOSAGE_FORM_SPECS.values():
        if spec.code not in df_existing:
            row = DosageFormTermRow(
                id=str(uuid4()),
                code=spec.code,
                canonical_name=spec.canonical_name,
                parent_code=spec.parent_code,
                synonyms_json=json.dumps(list(spec.synonyms)),
                verification_status="verified",
                is_active=True,
            )
            db.add(row)
            df_existing[spec.code] = row

    route_existing = {r.code: r for r in db.scalars(select(RouteTermRow)).all()}
    for spec in ROUTE_SPECS.values():
        if spec.code not in route_existing:
            row_r = RouteTermRow(
                id=str(uuid4()),
                code=spec.code,
                canonical_name=spec.canonical_name,
                synonyms_json=json.dumps(list(spec.synonyms)),
                verification_status="verified",
                is_active=True,
            )
            db.add(row_r)
            route_existing[spec.code] = row_r

    rel_existing = {r.code: r for r in db.scalars(select(ReleaseCharacteristicTermRow)).all()}
    for spec in RELEASE_SPECS.values():
        if spec.code not in rel_existing:
            row_rel = ReleaseCharacteristicTermRow(
                id=str(uuid4()),
                code=spec.code,
                canonical_name=spec.canonical_name,
                synonyms_json=json.dumps(list(spec.synonyms)),
                is_active=True,
            )
            db.add(row_rel)
            rel_existing[spec.code] = row_rel

    db.flush()
    return df_existing, route_existing, rel_existing
