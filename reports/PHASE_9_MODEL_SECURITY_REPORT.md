# Phase 9 Model Security & Governance Report

## Implemented Controls
- **HMAC-SHA256 Pre-Deserialization Verification**: `ModelGovernanceRegistry` signs and verifies artifacts using `hmac.new(signing_key, raw, hashlib.sha256)` alongside `artifact_sha256`. `verify_artifact_integrity()` and `verify_and_load_signed_bundle()` check both SHA-256 and HMAC-SHA256 *before* `pickle.loads(raw)` is ever invoked.
- **Signing Secret Configuration**: Added `model_signing_secret` to `Settings` (`backend/app/core/config.py`), requiring explicit configuration outside `local`/`test` environments.
- **Immutable `(model_id, version)`**: `register_trained_model()` rejects duplicate `(model_id, version)` registrations in both DB and in-memory modes.
- **Governed Inference & Rollback**: `deploy_model()` and `rollback_deployed_model()` update `ActiveDeployedModel` in `backend/app/medications/intelligence/ranker.py`, switching the actual bundle used by `rank_candidates_ml()` at inference time.
- **Append-Only Audit Trail**: Every lifecycle transition (`register`, `evaluate`, `submit_approval`, `approve`, `deploy`, `rollback`) writes a `ModelGovernanceAuditRow`.
