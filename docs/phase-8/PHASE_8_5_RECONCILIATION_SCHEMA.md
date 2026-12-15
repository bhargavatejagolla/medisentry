# Phase 8.5 — Reconciliation Snapshot Schema (`schema_version = "8.5.0"`)

- Table: `prescription_reconciliation_analyses` (`0024_phase8_recon_analyses`) with `analysis_version`, `verification_gate_passed`, `patient_history_incomplete`, `summary_json`, `findings_json`, and append-only patient-level RLS (`SELECT`, `INSERT`, `no_update`, `no_delete`).
