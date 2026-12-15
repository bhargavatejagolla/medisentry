# Phase 9.9 — Model Governance & Release Report (`PHASE_9_9_MODEL_GOVERNANCE_REPORT.md`)

- **Implemented & Tested:** `backend/app/medications/governance_registry.py` (`ModelGovernanceRegistry`, `ModelRegistryEntry`) + `GET /medications/intelligence/models`.
  - Enforces lifecycle states (`draft` -> `trained` -> `evaluated` -> `pending_approval` -> `approved` -> `deployed` -> `deprecated` / `rejected`).
  - Training never implies approval (`approval_status = "pending_governance_review"`).
  - Enforces controlled artifact directory (rejects path traversal `../`), SHA-256 cryptographic hash verification (`verify_artifact_integrity`), `feature_version` compatibility check, and deterministic `rollback_deployed_model()` to `rollback_target`.
- **Verification:** `test_9_9_model_governance_integrity_approval_and_rollback` passed (including tampered-artifact detection).
