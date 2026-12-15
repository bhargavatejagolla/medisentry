# Phase 9 Evidence Integrity Report

## Implemented Controls
- **Clinical Evidence vs. Catalogue Provenance Separation**: `MedicationIntelligenceResult` now distinguishes `catalogue_provenance` (knowledge graph edges from catalogue tables) from `evidence_references` (approved clinical reference chunks from `EvidenceRegistry`).
- **Strict Component Status**: `orchestrator.py` no longer marks `component_status["evidence"] = "ok"` based on graph edges. When no approved, unexpired, non-superseded clinical evidence matches, `component_status["evidence"]` is `"unavailable"`.
- **Historical Version Preservation & Supersession**: `EvidenceRegistry` keys sources by `(source_id, version)` in PostgreSQL and in memory. Calling `set_source_status(..., superseded_by="2026.1")` excludes the superseded version from `retrieve()` while `get_source_history(source_id)` preserves all historical versions.
- **Context Filtering**: `analyze_medication_intelligence` passes `jurisdiction` and `applicable_population` through to `EvidenceRegistry.retrieve()`.
- **Resolver vs. ML Disagreement**: `orchestrator.py` runs `detect_identity_conflicts` against the ML-selected top candidate (`ranked[0]`) and sets `resolver_ml_disagreement = True` when conflicts or mismatches occur.
