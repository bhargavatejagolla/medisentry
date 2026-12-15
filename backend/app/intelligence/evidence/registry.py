from __future__ import annotations

import hashlib
import re
from datetime import UTC, datetime
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

SourceStatus = Literal["pending_review", "approved", "suspended", "expired", "rejected"]


class EvidenceSourceRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: str
    source_name: str
    publisher: str
    source_type: str  # guideline | monograph | terminology_policy | label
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
    """Governed clinical evidence registry with approval lifecycle, hashing, and hybrid retrieval."""

    def __init__(self) -> None:
        self._sources: dict[str, EvidenceSourceRecord] = {}
        self._chunks: dict[str, list[EvidenceChunk]] = {}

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
        """Register source and deterministically chunk text; starts in 'pending_review' (never auto-approved)."""
        raw_bytes = raw_text.encode("utf-8")
        content_hash = hashlib.sha256(raw_bytes).hexdigest()

        # Detect duplicate or version change
        existing = self._sources.get(source_id)
        if existing and existing.content_hash == content_hash and existing.version == version:
            return existing, self._chunks.get(source_id, [])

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
        self._sources[source_id] = rec

        # Deterministic section/paragraph chunking preserving location
        paragraphs = [p.strip() for p in re.split(r"\n{2,}", raw_text) if p.strip()]
        chunks: list[EvidenceChunk] = []
        for idx, para in enumerate(paragraphs, start=1):
            sec_label = f"Section {idx}"
            chunks.append(
                EvidenceChunk(
                    chunk_id=f"{source_id}:{version}:c{idx}",
                    source_id=source_id,
                    source_name=source_name,
                    source_version=version,
                    section=sec_label,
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
                    medication_terms=[t.lower() for t in (medication_terms or [])],
                )
            )
        self._chunks[source_id] = chunks
        return rec, chunks

    def set_source_status(
        self,
        source_id: str,
        *,
        status: SourceStatus,
        reviewer_id: str,
        reason: str,
        superseded_by: str | None = None,
    ) -> EvidenceSourceRecord:
        if source_id not in self._sources:
            raise KeyError(f"Unknown source_id: {source_id}")
        now = datetime.now(UTC).isoformat()
        updated = self._sources[source_id].model_copy(
            update={
                "status": status,
                "reviewer_id": reviewer_id,
                "approved_at": now if status == "approved" else self._sources[source_id].approved_at,
                "status_reason": reason,
                "superseded_by": superseded_by,
            }
        )
        self._sources[source_id] = updated
        self._chunks[source_id] = [
            c.model_copy(update={"review_status": status}) for c in self._chunks.get(source_id, [])
        ]
        return updated

    def retrieve(
        self,
        query: str,
        *,
        jurisdiction: str | None = None,
        population: str | None = None,
        top_k: int = 5,
        today_iso: str | None = None,
    ) -> list[EvidenceChunk]:
        """Hybrid retrieval (exact ingredient + lexical token overlap) over approved, unexpired chunks only."""
        check_date = today_iso or datetime.now(UTC).date().isoformat()
        q_tokens = {t for t in re.findall(r"[a-z0-9]+", query.lower()) if len(t) >= 2}
        if not q_tokens:
            return []

        scored: list[tuple[float, EvidenceChunk]] = []
        for src_id, chunks in self._chunks.items():
            src = self._sources.get(src_id)
            if src is None or src.status != "approved":
                continue
            if src.effective_until and src.effective_until < check_date:
                continue
            if jurisdiction and src.jurisdiction.lower() != jurisdiction.lower():
                continue
            if population and src.applicable_population not in ("general", population):
                continue

            for chunk in chunks:
                if chunk.review_status != "approved":
                    continue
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
        return list(self._sources.values())
