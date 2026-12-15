# Phase 9 Persistence Report

## Database Schema (`0026_phase9_intelligence_persistence.py`)
Added 6 new ORM models in `backend/app/db/models/phase9.py` (total ORM tables: 72; with `alembic_version`: 73):

1. `evidence_sources` (`EvidenceSourceRow`): Composite unique constraint `uq_evidence_sources_source_ver` on `(source_id, version)`, `superseded_by`, `jurisdiction`, `applicable_population`, `status` check constraint.
2. `evidence_chunks` (`EvidenceChunkRow`): FK to `evidence_sources.id`, indexed by `source_row_id` and `review_status`.
3. `intelligence_feedback_events` (`FeedbackEventRow`): Organization-scoped (`organization_id` FK), `decision`, `approval_status`, `validation_issues_json`.
4. `intelligence_feedback_audits` (`FeedbackApprovalAuditRow`): Append-only audit log for feedback approval/dispute decisions (`feedback_id`, `organization_id`, `reviewer_id`, `decision`, `reason`).
5. `intelligence_model_registry` (`ModelRegistryRow`): Composite unique constraint `uq_intel_model_registry_id_ver` on `(model_id, version)`, `artifact_sha256`, `artifact_signature`, `rollback_target`, `status` check constraint.
6. `intelligence_model_audits` (`ModelGovernanceAuditRow`): Append-only audit log for `register`, `evaluate`, `submit_approval`, `approve`, `deploy`, and `rollback`.

## Verification
- `alembic upgrade head` applied `0026_phase9_intel_persist` to live Supabase PostgreSQL.
- `alembic check` returned `No new upgrade operations detected.`
- `test_db_restart_persistence_evidence_feedback_and_models` verified cross-session persistence across separate `sessionmaker` instances on a file-backed SQLite database.
