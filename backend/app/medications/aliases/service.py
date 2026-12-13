from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from uuid import uuid4

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.db.models.medication import (
    MedicationAliasEvidenceRow,
    MedicationAliasRow,
    MedicationAliasSuggestionRow,
)
from app.engine.normalizer import normalize_name

ALIAS_TYPES = frozenset(
    {
        "generic_synonym",
        "brand_alias",
        "spelling_variant",
        "abbreviation",
        "regional_name",
        "manufacturer_name",
        "source_alias",
        "curated_misspelling",
        "historical_name",
    }
)
ALIAS_TARGET_TYPES = frozenset({"ingredient", "concept", "product", "manufacturer", "dosage_form"})
ALIAS_VERIFICATION_STATUSES = frozenset(
    {"verified", "provisional", "suggested", "conflicting", "rejected", "retired", "expired"}
)


class AliasValidationError(ValueError):
    """Raised when alias registration or promotion violates Phase 4.7 rules."""


@dataclass(frozen=True, slots=True)
class AliasCandidate:
    alias_id: str
    alias_text: str
    normalized_alias: str
    alias_type: str
    target_type: str
    target_id: str
    verification_status: str
    approval_status: str
    source_name: str
    confidence: float


@dataclass(frozen=True, slots=True)
class AliasSearchResult:
    raw_query: str
    normalized_query: str
    candidates: list[AliasCandidate] = field(default_factory=list)
    is_ambiguous: bool = False


def normalize_alias_text(raw: str) -> str:
    """Delegate to the single authoritative normalizer while preserving empty check."""
    return normalize_name(raw)


def _target_fk_kwargs(target_type: str, target_id: str) -> dict[str, str | None]:
    if target_type not in ALIAS_TARGET_TYPES:
        raise AliasValidationError(f"Unsupported alias target_type: {target_type!r}")
    if not target_id.strip():
        raise AliasValidationError("target_id cannot be empty.")
    return {
        "ingredient_id": target_id if target_type == "ingredient" else None,
        "concept_id": target_id if target_type == "concept" else None,
        "product_id": target_id if target_type == "product" else None,
        "manufacturer_id": target_id if target_type == "manufacturer" else None,
        "dosage_form_id": target_id if target_type == "dosage_form" else None,
    }


def _extract_target_id(row: MedicationAliasRow) -> str:
    return (
        row.product_id
        or row.concept_id
        or row.ingredient_id
        or row.manufacturer_id
        or row.dosage_form_id
        or ""
    )


def register_alias(
    db: Session,
    *,
    alias_text: str,
    alias_type: str,
    target_type: str,
    target_id: str,
    source_name: str,
    source_record_id: str | None = None,
    source_url: str | None = None,
    evidence_type: str = "source_import",
    verification_method: str = "source_import",
    verification_status: str = "provisional",
    approval_status: str = "pending",
    confidence: float = 1.0,
    language_code: str = "en",
    region_code: str | None = None,
    valid_from: date | None = None,
    valid_until: date | None = None,
    catalogue_version_id: str | None = None,
    reviewed_by: str | None = None,
    notes: str | None = None,
) -> MedicationAliasRow:
    """Register a traceable medication alias + evidence; blocks DrugSetu bulk persistence."""
    if source_name.strip().lower().startswith("drugsetu"):
        raise AliasValidationError("DrugSetu is a live-only lookup source and cannot be persisted as catalogue aliases.")
    if alias_type not in ALIAS_TYPES:
        raise AliasValidationError(f"Unsupported alias_type: {alias_type!r}")
    if verification_status not in ALIAS_VERIFICATION_STATUSES:
        raise AliasValidationError(f"Unsupported verification_status: {verification_status!r}")
    if verification_status == "verified" and approval_status != "approved":
        raise AliasValidationError("A verified alias must have approval_status='approved'.")
    if verification_method in {"fuzzy", "phonetic"} and verification_status == "verified":
        raise AliasValidationError("Fuzzy or phonetic matching cannot independently verify an alias.")

    cleaned = " ".join(alias_text.split()).strip()
    if not cleaned:
        raise AliasValidationError("alias_text cannot be empty.")
    norm = normalize_alias_text(cleaned) or cleaned.lower()
    fks = _target_fk_kwargs(target_type, target_id)

    # Deduplicate identical active alias-target-source tuple
    existing = db.scalar(
        select(MedicationAliasRow).where(
            MedicationAliasRow.normalized_alias == norm,
            MedicationAliasRow.target_type == target_type,
            MedicationAliasRow.ingredient_id == fks["ingredient_id"],
            MedicationAliasRow.concept_id == fks["concept_id"],
            MedicationAliasRow.product_id == fks["product_id"],
            MedicationAliasRow.manufacturer_id == fks["manufacturer_id"],
            MedicationAliasRow.dosage_form_id == fks["dosage_form_id"],
            MedicationAliasRow.catalogue_version_id == catalogue_version_id,
            MedicationAliasRow.source_name == source_name,
        )
    )
    if existing is not None:
        return existing

    alias_row = MedicationAliasRow(
        id=str(uuid4()),
        alias_text=cleaned[:255],
        normalized_alias=norm[:255],
        alias_type=alias_type,
        target_type=target_type,
        ingredient_id=fks["ingredient_id"],
        concept_id=fks["concept_id"],
        product_id=fks["product_id"],
        manufacturer_id=fks["manufacturer_id"],
        dosage_form_id=fks["dosage_form_id"],
        language_code=language_code,
        region_code=region_code,
        source_name=source_name,
        source_record_id=source_record_id,
        verification_status=verification_status,
        approval_status=approval_status,
        confidence=confidence,
        valid_from=valid_from,
        valid_until=valid_until,
        catalogue_version_id=catalogue_version_id,
        reviewed_by=reviewed_by,
        reviewed_at=datetime.now(UTC) if reviewed_by else None,
    )
    db.add(alias_row)
    db.flush()

    db.add(
        MedicationAliasEvidenceRow(
            id=str(uuid4()),
            alias_id=alias_row.id,
            evidence_type=evidence_type,
            source_name=source_name,
            source_record_id=source_record_id,
            source_url=source_url,
            evidence_value=cleaned,
            verification_method=verification_method,
            confidence=confidence,
            reviewed_by=reviewed_by,
            notes=notes,
        )
    )
    db.flush()
    return alias_row


def propose_alias_suggestion(
    db: Session,
    *,
    proposed_alias: str,
    target_type: str,
    target_id: str,
    suggestion_method: str,
    confidence: float,
    source_name: str = "resolver_suggestion",
    alias_type: str = "spelling_variant",
) -> MedicationAliasSuggestionRow:
    """Record a pending fuzzy/phonetic alias suggestion without promoting it to verified."""
    if target_type not in ALIAS_TARGET_TYPES:
        raise AliasValidationError(f"Unsupported target_type: {target_type!r}")
    cleaned = " ".join(proposed_alias.split()).strip()
    if not cleaned:
        raise AliasValidationError("proposed_alias cannot be empty.")
    norm = normalize_alias_text(cleaned) or cleaned.lower()

    row = MedicationAliasSuggestionRow(
        id=str(uuid4()),
        proposed_alias=cleaned[:255],
        normalized_alias=norm[:255],
        alias_type=alias_type,
        target_type=target_type,
        target_id=target_id,
        suggestion_method=suggestion_method,
        confidence=confidence,
        source_name=source_name,
        review_status="pending",
    )
    db.add(row)
    db.flush()
    return row


def approve_alias_suggestion(
    db: Session,
    suggestion_id: str,
    *,
    reviewed_by: str,
    catalogue_version_id: str | None = None,
    notes: str | None = None,
) -> MedicationAliasRow:
    """Clinician/reviewer promotion of a pending alias suggestion into a verified alias."""
    suggestion = db.get(MedicationAliasSuggestionRow, suggestion_id)
    if suggestion is None:
        raise AliasValidationError(f"Alias suggestion not found: {suggestion_id}")
    if suggestion.review_status == "rejected":
        raise AliasValidationError("Cannot approve a rejected alias suggestion without a new review.")

    alias_row = register_alias(
        db,
        alias_text=suggestion.proposed_alias,
        alias_type=suggestion.alias_type,
        target_type=suggestion.target_type,
        target_id=suggestion.target_id,
        source_name=suggestion.source_name,
        evidence_type="clinician_review",
        verification_method="human_review",
        verification_status="verified",
        approval_status="approved",
        confidence=suggestion.confidence,
        catalogue_version_id=catalogue_version_id,
        reviewed_by=reviewed_by,
        notes=notes,
    )
    suggestion.review_status = "approved"
    suggestion.promoted_alias_id = alias_row.id
    suggestion.reviewed_by = reviewed_by
    suggestion.reviewed_at = datetime.now(UTC)
    db.flush()
    return alias_row


def reject_alias_suggestion(
    db: Session,
    suggestion_id: str,
    *,
    reviewed_by: str,
    rejection_reason: str,
) -> MedicationAliasSuggestionRow:
    suggestion = db.get(MedicationAliasSuggestionRow, suggestion_id)
    if suggestion is None:
        raise AliasValidationError(f"Alias suggestion not found: {suggestion_id}")
    if not rejection_reason.strip():
        raise AliasValidationError("rejection_reason is required.")

    suggestion.review_status = "rejected"
    suggestion.reviewed_by = reviewed_by
    suggestion.reviewed_at = datetime.now(UTC)
    suggestion.rejection_reason = rejection_reason.strip()
    db.flush()
    return suggestion


def retire_alias(
    db: Session,
    alias_id: str,
    *,
    reviewed_by: str,
    valid_until: date | None = None,
    reason: str | None = None,
) -> MedicationAliasRow:
    alias_row = db.get(MedicationAliasRow, alias_id)
    if alias_row is None:
        raise AliasValidationError(f"Alias not found: {alias_id}")
    alias_row.verification_status = "retired"
    alias_row.approval_status = "retired"
    alias_row.valid_until = valid_until or date.today()
    alias_row.reviewed_by = reviewed_by
    alias_row.reviewed_at = datetime.now(UTC)
    if reason:
        alias_row.rejection_reason = reason
    db.flush()
    return alias_row


def search_aliases(
    db: Session,
    query: str,
    *,
    catalogue_version_id: str | None = None,
    include_unverified: bool = False,
    as_of_date: date | None = None,
) -> AliasSearchResult:
    """Search aliases by normalized text; returns all active candidates for ambiguity handling."""
    norm = normalize_alias_text(query) or query.strip().lower()
    if not norm:
        return AliasSearchResult(raw_query=query, normalized_query="", candidates=[], is_ambiguous=False)

    check_date = as_of_date or date.today()
    filters = [
        MedicationAliasRow.normalized_alias == norm,
        MedicationAliasRow.verification_status.not_in(("rejected", "retired", "expired")),
        or_(MedicationAliasRow.valid_from.is_(None), MedicationAliasRow.valid_from <= check_date),
        or_(MedicationAliasRow.valid_until.is_(None), MedicationAliasRow.valid_until >= check_date),
    ]
    if not include_unverified:
        filters.append(MedicationAliasRow.verification_status == "verified")
        filters.append(MedicationAliasRow.approval_status == "approved")
    if catalogue_version_id is not None:
        filters.append(
            or_(
                MedicationAliasRow.catalogue_version_id == catalogue_version_id,
                MedicationAliasRow.catalogue_version_id.is_(None),
            )
        )

    rows = list(db.scalars(select(MedicationAliasRow).where(and_(*filters))).all())
    candidates: list[AliasCandidate] = []
    distinct_targets: set[tuple[str, str]] = set()
    for r in rows:
        tid = _extract_target_id(r)
        distinct_targets.add((r.target_type, tid))
        candidates.append(
            AliasCandidate(
                alias_id=r.id,
                alias_text=r.alias_text,
                normalized_alias=r.normalized_alias,
                alias_type=r.alias_type,
                target_type=r.target_type,
                target_id=tid,
                verification_status=r.verification_status,
                approval_status=r.approval_status,
                source_name=r.source_name,
                confidence=r.confidence,
            )
        )

    return AliasSearchResult(
        raw_query=query,
        normalized_query=norm,
        candidates=candidates,
        is_ambiguous=len(distinct_targets) > 1,
    )
