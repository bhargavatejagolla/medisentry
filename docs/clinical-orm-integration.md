# MediSentry — Phase 2.3.5–2.3.7 Clinical ORM Integration

## Connected 33-Table Architecture
- `identity.py` (7 tables): `profiles`, `organizations`, `roles`, `permissions`, `role_permissions`, `organization_memberships`, `patient_access`
- `patient.py` (8 tables): `patients`, `patient_identifiers`, `patient_conditions`, `patient_allergies`, `clinical_observations`, `patient_encounters`, `patient_care_teams`, `patient_consents`
- `medication.py` (12 tables): `medication_catalogue_versions`, `medication_ingredients`, `medication_concepts`, `medication_concept_ingredients`, `medication_products`, `medication_sources`, `patient_medications`, `medication_reconciliation_sessions`, `medication_reconciliation_items`, `medication_changes`, `medication_orders`, `medication_administrations`
- `safety.py` (5 tables): `assessments`, `assessment_medication_snapshots`, `alerts`, `clinical_evidence`, `alert_reviews`
- `audit.py` (1 table): `audit_events`

## Session & Integrity
- `SessionLocal` uses `expire_on_commit=False` and explicit commit/rollback boundaries (`get_db()` + `session_scope()`).
- Confidence scores constrained to `[0, 1]`; controlled vocabulary `CHECK` constraints on reconciliation, resolution, review decisions, and audit outcomes.
- Pure Python `backend/app/engine/` remains 100% independent of SQLAlchemy and Supabase.
