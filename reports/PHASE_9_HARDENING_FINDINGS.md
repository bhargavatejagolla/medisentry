# Phase 9.5–9.9 Deep Hardening Findings

## Summary of Findings & Remediations

| Area | Original Gap (at `80e8ea7`) | Remediation Implemented |
| :--- | :--- | :--- |
| **Evidence Integrity** | `post_analyze_intelligence()` did not pass `EvidenceRegistry`; graph edges were mixed into `evidence_references` and marked `"ok"`; `(source_id, version)` overwritten on re-ingest. | Injected `EvidenceRegistry(db=db)` in `analyze_medication_intelligence`, separated `catalogue_provenance` from `evidence_references`, added `superseded_by` + `get_source_history()`, and enforced `jurisdiction` + `applicable_population` filtering. |
| **Persistence** | Evidence, feedback, and model governance registries lived only in memory. | Added 6 PostgreSQL/SQLAlchemy tables (`0026_phase9_intelligence_persistence.py`) and wired `EvidenceRegistry`, `FeedbackIntelligenceStore`, and `ModelGovernanceRegistry` to `Session`. |
| **Feedback & PII** | `ambiguous`/`corrected` could map to `0`; raw free-text PII was not scrubbed on export; no append-only governance audit table; client could supply `reviewer_id`. | Added `scrub_free_text_pii()`, task-specific `_label_for_task()`, `FeedbackApprovalAuditRow`, and server-derived `reviewer_id = str(context.user_id)`. |
| **Model Security** | Plain `pickle.load()` without HMAC verification; mutable `(model_id, version)`; `deploy_model`/`rollback_deployed_model` did not affect `rank_candidates_ml`. | Added HMAC-SHA256 verification *before* `pickle.loads()`, immutable `(model_id, version)` enforcement, `ModelGovernanceAuditRow`, and `ActiveDeployedModel` pointer wired into `rank_candidates_ml`. |
| **Orchestrator Consistency** | `detect_identity_conflicts` was not compared against ML-selected top candidate (`ranked[0]`). | Compared extracted identity against `ranked[0]` and surfaced `resolver_ml_disagreement`. |
| **Governance APIs & UI** | Missing POST/GET governance routes and frontend `/intelligence` workspace. | Added full authenticated governance routes in `medication_intelligence.py` and `frontend/app/intelligence/page.tsx` + nav link. |
