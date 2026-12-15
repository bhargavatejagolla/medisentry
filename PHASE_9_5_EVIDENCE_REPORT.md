# Phase 9.5 — Evidence Retrieval & Graph Grounding Report (`PHASE_9_5_EVIDENCE_REPORT.md`)

- **Implemented & Tested:** `backend/app/intelligence/evidence/registry.py` (`EvidenceRegistry`, `EvidenceSourceRecord`, `EvidenceChunk`) + `GET /medications/intelligence/evidence/search`.
  - Lifecycle states: `pending_review`, `approved`, `suspended`, `expired`, `rejected`. Newly ingested documents default to `pending_review` (never auto-approved).
  - Deterministic SHA-256 hashing, section chunking with `source_location`, duplicate/version-change detection, and hybrid retrieval (exact ingredient/term matching + lexical overlap) filtered by `approved`, unexpired `effective_until`, `jurisdiction`, and `applicable_population`.
  - Extended `GraphEdgeType` (`backend/app/medications/graph/schemas.py`) with `SUPPORTED_BY`, `CONTRADICTED_BY`, `APPLIES_TO`, `SUPERSEDES`, `REVIEWED_AGAINST`.
- **Partially Implemented / Deferred:** Evidence records currently live in-memory via `EvidenceRegistry`; persistent PostgreSQL evidence tables & local embeddings (`nomic-embed-text`) are deferred until live catalogue ingestion.
- **Verification:** `test_9_5_evidence_registry_ingestion_expiry_and_jurisdiction` passed.
