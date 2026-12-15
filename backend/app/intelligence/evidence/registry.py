from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import EvidenceChunkRow, EvidenceSourceRow

SourceStatus = Literal["pending_review", "approved", "suspended", "expired", "rejected"]


class EvidenceSourceRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: str
    source_name: str
    publisher: str
    source_type: str
    jurisdiction: str = "India"
    applicable_population: str = "general"
    version: str
    publication_date: str | None = None
    retrieval_date: str
    effective_from: str | None = None
    effective_until: str | None = None
    content_hash: str
    licence: str
    permitted_use: str = "clinical_decision_support_reference"
    redistribution_allowed: bool = False
    training_allowed: bool = False
    status: SourceStatus = "pending_review"
    reviewer_id: str | None = None
    approved_at: str | None = None
    status_reason: str | None = None
    superseded_by: str | None = None


class EvidenceChunk(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chunk_id: str
    source_id: str
    source_name: str
    source_version: str
    section: str
    page_number: int | None = None
    source_location: str
    passage: str
    content_hash: str
    jurisdiction: str
    applicable_population: str
    evidence_type: str
    review_status: SourceStatus
    effective_until: str | None = None
    limitations: str | None = None
    medication_terms: list[str] = Field(default_factory=list)


class EvidenceRegistry:
    """Governed clinical evidence registry with PostgreSQL persistence and immutable version history."""

    def __init__(self, db: Session | None = None) -> None:
        self._db = db
        self._sources: dict[tuple[str, str], EvidenceSourceRecord] = {}
        self._chunks: dict[tuple[str, str], list[EvidenceChunk]] = {}

    @staticmethod
    def _row_to_source(r: EvidenceSourceRow) -> EvidenceSourceRecord:
        return EvidenceSourceRecord(
            source_id=r.source_id,
            source_name=r.source_name,
            publisher=r.publisher,
            source_type=r.source_type,
            jurisdiction=r.jurisdiction,
            applicable_population=r.applicable_population,
            version=r.version,
            publication_date=r.publication_date,
            retrieval_date=r.retrieval_date,
            effective_from=r.effective_from,
            effective_until=r.effective_until,
            content_hash=r.content_hash,
            licence=r.licence,
            permitted_use=r.permitted_use,
            redistribution_allowed=r.redistribution_allowed,
            training_allowed=r.training_allowed,
            status=r.status,  # type: ignore[arg-type]
            reviewer_id=r.reviewer_id,
            approved_at=r.approved_at,
            status_reason=r.status_reason,
            superseded_by=r.superseded_by,
        )

    @staticmethod
    def _row_to_chunk(c: EvidenceChunkRow) -> EvidenceChunk:
        try:
            terms = [str(t) for t in json.loads(c.medication_terms_json)]
        except Exception:
            terms = []
        return EvidenceChunk(
            chunk_id=c.chunk_id,
            source_id=c.source_id,
            source_name=c.source_name,
            source_version=c.source_version,
            section=c.section,
            page_number=c.page_number,
            source_location=c.source_location,
            passage=c.passage,
            content_hash=c.content_hash,
            jurisdiction=c.jurisdiction,
            applicable_population=c.applicable_population,
            evidence_type=c.evidence_type,
            review_status=c.review_status,  # type: ignore[arg-type]
            effective_until=c.effective_until,
            limitations=c.limitations,
            medication_terms=terms,
        )

    def register_and_ingest(
        self,
        *,
        source_id: str,
        source_name: str,
        publisher: str,
        source_type: str,
        version: str,
        raw_text: str,
        licence: str,
        jurisdiction: str = "India",
        applicable_population: str = "general",
        publication_date: str | None = None,
        effective_from: str | None = None,
        effective_until: str | None = None,
        redistribution_allowed: bool = False,
        training_allowed: bool = False,
        medication_terms: list[str] | None = None,
        limitations: str | None = None,
    ) -> tuple[EvidenceSourceRecord, list[EvidenceChunk]]:
        """Register (source_id, version) preserving all historical versions; starts in 'pending_review'."""
        content_hash = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()
        paragraphs = [p.strip() for p in re.split(r"\n{2,}", raw_text) if p.strip()]
        terms_lower = [t.lower() for t in (medication_terms or [])]

        if self._db is not None:
            existing_row = self._db.scalar(
                select(EvidenceSourceRow).where(
                    EvidenceSourceRow.source_id == source_id,
                    EvidenceSourceRow.version == version,
                )
            )
            if existing_row is not None:
                if existing_row.content_hash != content_hash:
                    raise ValueError(f"Source {source_id}@{version} already exists with different content hash.")
                existing_chunks = list(
                    self._db.scalars(
                        select(EvidenceChunkRow).where(EvidenceChunkRow.source_row_id == existing_row.id)
                    ).all()
                )
                return self._row_to_source(existing_row), [self._row_to_chunk(c) for c in existing_chunks]

            src_row = EvidenceSourceRow(
                id=str(uuid4()),
                source_id=source_id,
                version=version,
                source_name=source_name,
                publisher=publisher,
                source_type=source_type,
                jurisdiction=jurisdiction,
                applicable_population=applicable_population,
                publication_date=publication_date,
                retrieval_date=datetime.now(UTC).date().isoformat(),
                effective_from=effective_from,
                effective_until=effective_until,
                content_hash=content_hash,
                licence=licence,
                redistribution_allowed=redistribution_allowed,
                training_allowed=training_allowed,
                status="pending_review",
            )
            self._db.add(src_row)
            self._db.flush()

            chunk_rows: list[EvidenceChunkRow] = []
            for idx, para in enumerate(paragraphs, start=1):
                cr = EvidenceChunkRow(
                    id=str(uuid4()),
                    source_row_id=src_row.id,
                    chunk_id=f"{source_id}:{version}:c{idx}",
                    source_id=source_id,
                    source_name=source_name,
                    source_version=version,
                    section=f"Section {idx}",
                    page_number=1,
                    source_location=f"{source_id}@{version}#section-{idx}",
                    passage=para,
                    content_hash=hashlib.sha256(para.encode("utf-8")).hexdigest(),
                    jurisdiction=jurisdiction,
                    applicable_population=applicable_population,
                    evidence_type=source_type,
                    review_status="pending_review",
                    effective_until=effective_until,
                    limitations=limitations,
                    medication_terms_json=json.dumps(terms_lower),
                )
                self._db.add(cr)
                chunk_rows.append(cr)
            self._db.commit()
            return self._row_to_source(src_row), [self._row_to_chunk(c) for c in chunk_rows]

        key = (source_id, version)
        if key in self._sources:
            existing = self._sources[key]
            if existing.content_hash != content_hash:
                raise ValueError(f"Source {source_id}@{version} already exists with different content hash.")
            return existing, self._chunks.get(key, [])

        rec = EvidenceSourceRecord(
            source_id=source_id,
            source_name=source_name,
            publisher=publisher,
            source_type=source_type,
            jurisdiction=jurisdiction,
            applicable_population=applicable_population,
            version=version,
            publication_date=publication_date,
            retrieval_date=datetime.now(UTC).date().isoformat(),
            effective_from=effective_from,
            effective_until=effective_until,
            content_hash=content_hash,
            licence=licence,
            redistribution_allowed=redistribution_allowed,
            training_allowed=training_allowed,
            status="pending_review",
        )
        self._sources[key] = rec
        chunks = [
            EvidenceChunk(
                chunk_id=f"{source_id}:{version}:c{idx}",
                source_id=source_id,
                source_name=source_name,
                source_version=version,
                section=f"Section {idx}",
                page_number=1,
                source_location=f"{source_id}@{version}#section-{idx}",
                passage=para,
                content_hash=hashlib.sha256(para.encode("utf-8")).hexdigest(),
                jurisdiction=jurisdiction,
                applicable_population=applicable_population,
                evidence_type=source_type,
                review_status="pending_review",
                effective_until=effective_until,
                limitations=limitations,
                medication_terms=terms_lower,
            )
            for idx, para in enumerate(paragraphs, start=1)
        ]
        self._chunks[key] = chunks
        return rec, chunks

    def set_source_status(
        self,
        source_id: str,
        *,
        status: SourceStatus,
        reviewer_id: str,
        reason: str,
        version: str | None = None,
        superseded_by: str | None = None,
    ) -> EvidenceSourceRecord:
        now = datetime.now(UTC).isoformat()
        if self._db is not None:
            stmt = select(EvidenceSourceRow).where(EvidenceSourceRow.source_id == source_id)
            if version is not None:
                stmt = stmt.where(EvidenceSourceRow.version == version)
            stmt = stmt.order_by(EvidenceSourceRow.created_at.desc()).limit(1)
            row = self._db.scalar(stmt)
            if row is None:
                raise KeyError(f"Unknown source: {source_id} (version={version})")
            row.status = status
            row.reviewer_id = reviewer_id
            if status == "approved":
                row.approved_at = now
            row.status_reason = reason
            if superseded_by is not None:
                row.superseded_by = superseded_by
            chunk_rows = list(
                self._db.scalars(select(EvidenceChunkRow).where(EvidenceChunkRow.source_row_id == row.id)).all()
            )
            for cr in chunk_rows:
                cr.review_status = status
            self._db.commit()
            self._db.refresh(row)
            return self._row_to_source(row)

        matching_keys = [k for k in self._sources if k[0] == source_id and (version is None or k[1] == version)]
        if not matching_keys:
            raise KeyError(f"Unknown source: {source_id} (version={version})")
        key = matching_keys[-1]
        updated = self._sources[key].model_copy(
            update={
                "status": status,
                "reviewer_id": reviewer_id,
                "approved_at": now if status == "approved" else self._sources[key].approved_at,
                "status_reason": reason,
                "superseded_by": superseded_by if superseded_by is not None else self._sources[key].superseded_by,
            }
        )
        self._sources[key] = updated
        self._chunks[key] = [c.model_copy(update={"review_status": status}) for c in self._chunks.get(key, [])]
        return updated

    def get_source_history(self, source_id: str) -> list[EvidenceSourceRecord]:
        if self._db is not None:
            rows = list(
                self._db.scalars(
                    select(EvidenceSourceRow)
                    .where(EvidenceSourceRow.source_id == source_id)
                    .order_by(EvidenceSourceRow.created_at.asc())
                ).all()
            )
            return [self._row_to_source(r) for r in rows]
        return [v for k, v in self._sources.items() if k[0] == source_id]

    def retrieve(
        self,
        query: str,
        *,
        jurisdiction: str | None = None,
        population: str | None = None,
        top_k: int = 5,
        today_iso: str | None = None,
    ) -> list[EvidenceChunk]:
        """Hybrid retrieval over strictly approved, unexpired, non-superseded evidence chunks."""
        check_date = today_iso or datetime.now(UTC).date().isoformat()
        q_tokens = {t for t in re.findall(r"[a-z0-9]+", query.lower()) if len(t) >= 2}
        if not q_tokens:
            return []

        if self._db is not None:
            sources = list(self._db.scalars(select(EvidenceSourceRow).where(EvidenceSourceRow.status == "approved")).all())
            valid_src_ids: set[str] = set()
            for src in sources:
                if src.superseded_by:
                    continue
                if src.effective_until and src.effective_until < check_date:
                    continue
                if jurisdiction and src.jurisdiction.lower() != jurisdiction.lower():
                    continue
                if population and src.applicable_population not in ("general", population):
                    continue
                valid_src_ids.add(src.id)
            if not valid_src_ids:
                return []
            candidate_chunks = [
                self._row_to_chunk(c)
                for c in self._db.scalars(
                    select(EvidenceChunkRow).where(
                        EvidenceChunkRow.source_row_id.in_(valid_src_ids),
                        EvidenceChunkRow.review_status == "approved",
                    )
                ).all()
            ]
        else:
            candidate_chunks = []
            for key, chunks in self._chunks.items():
                src_rec = self._sources.get(key)
                if src_rec is None or src_rec.status != "approved" or src_rec.superseded_by:
                    continue
                if src_rec.effective_until and src_rec.effective_until < check_date:
                    continue
                if jurisdiction and src_rec.jurisdiction.lower() != jurisdiction.lower():
                    continue
                if population and src_rec.applicable_population not in ("general", population):
                    continue
                candidate_chunks.extend(c for c in chunks if c.review_status == "approved")

        scored: list[tuple[float, EvidenceChunk]] = []
        for chunk in candidate_chunks:
            if chunk.effective_until and chunk.effective_until < check_date:
                continue
            p_tokens = set(re.findall(r"[a-z0-9]+", chunk.passage.lower()))
            term_hits = len(q_tokens & set(chunk.medication_terms))
            lex_hits = len(q_tokens & p_tokens)
            if term_hits == 0 and lex_hits == 0:
                continue
            score = (2.0 * term_hits) + (lex_hits / max(1, len(q_tokens)))
            scored.append((score, chunk))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [c for _s, c in scored[:top_k]]

    def list_sources(self) -> list[EvidenceSourceRecord]:
        if self._db is not None:
            return [
                self._row_to_source(r)
                for r in self._db.scalars(
                    select(EvidenceSourceRow).order_by(EvidenceSourceRow.created_at.desc())
                ).all()
            ]
        return list(self._sources.values())
