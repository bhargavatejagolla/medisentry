# Phase 9 Evaluation Expansion & Red-Team Report

## Test Suite Expansion (`backend/tests/integration/test_phase9_hardening.py`)
Added 7 targeted integration/hardening test functions covering:
1. `test_db_restart_persistence_evidence_feedback_and_models`: Verifies cross-session SQLite persistence across separate `sessionmaker` instances for evidence, feedback, and models + audit history.
2. `test_evidence_multi_version_supersession_and_population_filtering`: Verifies `(source_id, version)` history retention, `superseded_by` exclusion, and `jurisdiction` / `population` filtering.
3. `test_orchestrator_separates_catalogue_provenance_from_evidence`: Verifies `component_status["evidence"] == "unavailable"` and `evidence_references == []` when no approved clinical evidence exists.
4. `test_feedback_pii_scrubbing_and_task_specific_labels`: Verifies PII redaction (names, DOBs, MRNs, phones, emails) and task-specific label exports (`candidate_ranking`, `ambiguity_abstention`, `entity_extraction`, `hard_negatives`).
5. `test_model_hmac_tamper_rejection_and_rollback_changes_inference`: Verifies immutable `(model_id, version)`, tampered/corrupted artifact rejection before `pickle.loads`, wrong-signature rejection, and `rollback_deployed_model()` switching `rank_candidates_ml()` output from `ranker-v2` back to `ranker-v1`.
6. `test_governance_api_rbac_403_and_cross_tenant_isolation`: Verifies fail-closed unauthenticated/unauthorized `POST` responses and cross-organization feedback isolation.
7. `test_red_team_release_route_and_prompt_injection`: Verifies deterministic detection of `dosage_form_conflict`, `route_conflict`, and `release_conflict`.
