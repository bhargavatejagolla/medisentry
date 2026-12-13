# MediSentry — Phase 4.20 Medication Intelligence Release Hardening

**Checkpoint:** Phase 4 Release Freeze (prior to Phase 5 Clinical Safety Engine)

## 1. Release Acceptance Verification

| Gate | Scope | Verification |
| --- | --- | --- |
| **4.20.1 Full Workflow E2E** | Publish version -> Search -> Resolve -> Clinician Confirm -> `PatientMedicationRow` + `MedicationChangeRow` + `AuditEventRow` | `backend/tests/integration/test_phase_4_20_release_hardening.py` |
| **4.20.2 Authorization & Cross-Patient Isolation** | `organization.manage` required for publish; `patient.write` required for reviews; cross-patient access denied (`403`) | Verified via FastAPI `TestClient` + RBAC + `PatientAccessRow` |
| **4.20.3 Database Integrity** | Alembic `0001`–`0015` upgrade, downgrade, legacy data preservation, and `alembic check` | `tests/migrations/test_alembic_migrations.py` + live Supabase `0015_identity_reviews` |
| **4.20.4–4.20.5 Resolver & Calibration** | Exact, alias, unit-equivalent (`0.5 g == 500 mg`), concentration, route mismatch, typo, unmatched (`0` false auto-confirms, Brier < 0.15) | `test_phase_4_20_resolver_benchmark_and_calibration_metrics` |
| **4.20.6 Search Latency** | Indexed `/medications/search` p95 latency < 200 ms across 20 sequential calls | Verified in `test_phase_4_20_e2e_workflow_rbac_failure_and_latency` |
| **4.20.7–4.20.8 Governance & Failure Handling** | Fail-closed catalogue version lookup, missing reason `400`, missing product `404` | Verified in unit & integration tests |
| **4.20.9–4.20.10 Security & Docs** | Supabase RLS enabled/forced on all 50 ORM tables; `.env` gitignored; DrugSetu live-only | Verified |

## 2. Documented Limitations

- **Confidence Scores**: `calibrated_confidence` is currently a deterministic, evidence-weighted heuristic (`0..1`) capped at `0.84` for fuzzy/phonetic matches; empirical Platt/isotonic probability calibration requires a larger labelled clinical dataset in Phase 9.
- **Clinical Safety Boundary**: Phase 4 resolves medication identities and product attributes only. An empty alert list or resolved identity never establishes that a medication list is clinically safe; deterministic safety evaluation belongs to Phase 5 (and the isolated HC-04 module `backend/app/h4/`).
