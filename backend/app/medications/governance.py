from __future__ import annotations

from datetime import UTC, datetime
import json
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models.medication import (
    MedicationCatalogueVersionRow,
    MedicationConceptRow,
    MedicationProductRow,
)


class CatalogueGovernanceError(ValueError):
    """Raised when a catalogue version transition violates governance rules."""


def list_catalogue_versions(db: Session) -> list[dict[str, Any]]:
    rows = list(
        db.scalars(
            select(MedicationCatalogueVersionRow).order_by(
                MedicationCatalogueVersionRow.created_at.desc()
            )
        ).all()
    )
    return [
        {
            "id": r.id,
            "version_tag": r.version_tag,
            "source_name": r.source_name,
            "source_release": r.source_release,
            "status": r.status,
            "is_active": r.is_active,
            "imported_at": r.imported_at.isoformat() if r.imported_at else None,
            "published_at": r.published_at.isoformat() if r.published_at else None,
            "checksum_sha256": r.checksum_sha256,
        }
        for r in rows
    ]


def validate_catalogue_version(db: Session, version_id: str) -> MedicationCatalogueVersionRow:
    ver = db.get(MedicationCatalogueVersionRow, version_id)
    if ver is None:
        raise CatalogueGovernanceError(f"Catalogue version not found: {version_id}")
    if ver.status not in ("draft", "validated"):
        raise CatalogueGovernanceError(
            f"Only draft/validated versions can be validated (current status={ver.status!r})."
        )
    product_count = db.scalar(
        select(func.count(MedicationProductRow.id)).where(
            MedicationProductRow.catalogue_version_id == version_id
        )
    ) or 0
    concept_count = db.scalar(
        select(func.count(MedicationConceptRow.id)).where(
            MedicationConceptRow.catalogue_version_id == version_id
        )
    ) or 0
    if product_count == 0 and concept_count == 0:
        raise CatalogueGovernanceError("Cannot validate an empty catalogue version.")

    ver.status = "validated"
    meta = json.loads(ver.metadata_json or "{}")
    meta["validated_at"] = datetime.now(UTC).isoformat()
    meta["product_count"] = product_count
    meta["concept_count"] = concept_count
    ver.metadata_json = json.dumps(meta)
    db.flush()
    return ver


def publish_catalogue_version(
    db: Session,
    version_id: str,
    *,
    reviewed_by: str | None = None,
) -> MedicationCatalogueVersionRow:
    ver = db.get(MedicationCatalogueVersionRow, version_id)
    if ver is None:
        raise CatalogueGovernanceError(f"Catalogue version not found: {version_id}")
    if ver.status not in ("draft", "validated"):
        raise CatalogueGovernanceError(
            f"Cannot publish catalogue version in status {ver.status!r}."
        )
    if ver.status == "draft":
        validate_catalogue_version(db, version_id)

    # Retire any currently active published version for the same source_name
    previous_active = list(
        db.scalars(
            select(MedicationCatalogueVersionRow).where(
                MedicationCatalogueVersionRow.source_name == ver.source_name,
                MedicationCatalogueVersionRow.is_active.is_(True),
                MedicationCatalogueVersionRow.id != ver.id,
            )
        ).all()
    )
    for prev in previous_active:
        prev.is_active = False
        prev.status = "retired"
    if previous_active:
        db.flush()

    ver.status = "published"
    ver.is_active = True
    ver.published_at = datetime.now(UTC)
    if reviewed_by:
        meta = json.loads(ver.metadata_json or "{}")
        meta["published_by"] = reviewed_by
        ver.metadata_json = json.dumps(meta)
    db.flush()
    return ver


def retire_catalogue_version(db: Session, version_id: str) -> MedicationCatalogueVersionRow:
    ver = db.get(MedicationCatalogueVersionRow, version_id)
    if ver is None:
        raise CatalogueGovernanceError(f"Catalogue version not found: {version_id}")
    ver.is_active = False
    ver.status = "retired"
    db.flush()
    return ver
