# MediSentry — Phase 2.3.5–2.3.7 Clinical ORM Integration

**Scope:** Medication and reconciliation models; assessment, safety, evidence and audit models; relationships, constraints, session lifecycle and verification.

**Status:** ORM implementation and focused SQLite verification complete. Production database migration, Supabase Auth/RLS verification and full application regression remain separate work in later roadmap phases.

## 1. Design standards

1. **Clinical provenance:** preserve where a medication fact came from, when it was captured, who recorded it and how reliable the source is.
2. **Separate clinical concepts:** a normalized medication concept, a marketed product, a patient-reported medication, a clinician order and an administration event are different records.
3. **Uncertainty is first-class:** unresolved, candidate, ambiguous, confirmed and rejected medication matches are represented explicitly. A confidence score is constrained to 0–1; a high score does not itself constitute clinical verification.
4. **Reconciliation is a workflow:** sessions contain individual reported items, matching decisions, reviewer identity and completion state. The workflow records limitations and whether completeness was acknowledged; it does not assert that an incomplete list is safe.
5. **Assessment reproducibility:** assessments can reference the reconciliation session used and preserve medication snapshots so later medication edits do not silently rewrite the historical assessment input.
6. **Explainability:** evidence is stored with its type, source, version, locator and explanatory payload. Alerts can have multiple evidence records and an append-only review history.
7. **Auditability:** audit events record actor, patient/organization scope, action, target, outcome, request metadata and structured details. The polymorphic target intentionally has no generic FK; domain-specific FKs are retained where possible.
8. **Historical integrity:** clinical history and audit/review records are not configured for automatic delete-orphan cascades. Patient and clinical records use restrictive database delete behavior where appropriate. Corrections should be represented as new events/status changes, not silent destructive edits.
9. **Tenant integrity:** patient identifiers and encounters include composite organization/patient foreign keys so their organization must match the owning patient. This is a database integrity guard, not a replacement for authorization or RLS.
10. **Portable UUIDs:** UUIDs remain canonical strings in Python and SQLite and use native UUID storage in PostgreSQL through the shared GUID type.
11. **Migration-first production:** `Base.metadata.create_all()` is for local development and isolated tests only. Production/staging schema evolution must use reviewed Alembic migrations.
12. **Human accountability:** the data model records clinician review and decisions. It does not autonomously stop, prescribe or change medication.

## 2. Medication catalogue and medication history

| Model | Purpose | Key connections |
|---|---|---|
| `MedicationIngredientRow` | Normalized active ingredient identity and optional terminology code | Links to concepts through ingredient associations |
| `MedicationConceptRow` | Normalized clinical drug concept, strength, form, route and catalogue version | Ingredients, products, patient medication records and orders |
| `MedicationConceptIngredientRow` | Many-to-many concept/ingredient link with amount and active ingredient flag | Concept + ingredient |
| `MedicationProductRow` | Brand/manufacturer/marketed product identity | Belongs to a clinical medication concept |
| `MedicationSourceRow` | Provenance for patient reports, prescriptions, discharge documents, EHR imports, pharmacies and clinician entry | Patient + capturing profile; medication entries and reconciliation items |
| `PatientMedicationRow` | Patient-specific medication history; preserves all existing resolver and assessment fields | Patient + optional catalogue concept + optional source |
| `MedicationChangeRow` | Append-only record of medication changes and before/after values | Medication record + optional reconciliation session + actor |
| `MedicationOrderRow` | Clinician prescription/order | Patient + medication concept + optional encounter + prescriber |
| `MedicationAdministrationRow` | Actual administration or non-administration event | Patient + optional order + optional medication concept + administering profile |

The existing `PatientMedicationRow` name and fields remain available to the existing assessment service. Additional nullable links and timestamps are additive. Existing imports such as `from app.db.models import PatientMedicationRow` remain supported.

## 3. Medication reconciliation workflow

`MedicationReconciliationSessionRow` is the parent workflow record. It captures patient, optional encounter, starter/completer, lifecycle state, start/completion timestamps, completeness acknowledgement and limitations.

`MedicationReconciliationItemRow` captures each reported medication independently. It stores the original reported name and dose details, source, optional existing patient medication, candidate normalized concept, match status, confidence, method, clinician decision, reason and reviewer.

Allowed session states: `draft`, `in_progress`, `needs_review`, `completed`, `cancelled`.

Allowed match states: `unmatched`, `candidate`, `ambiguous`, `confirmed`, `rejected`.

Allowed decisions: `unreviewed`, `continue`, `start`, `stop`, `change`, `duplicate`, `not_taking`, `unable_to_verify`.

A confidence check constraint enforces 0–1. The application must still require the appropriate human review for ambiguous/high-impact decisions. Do not convert a confidence score into a claim that the medication list is complete or safe.

## 4. Assessment, safety and evidence

- `AssessmentRow` now optionally references the reconciliation session used for the assessment.
- `AssessmentMedicationSnapshotRow` stores the medication identity and normalized input snapshot used by an assessment.
- `ClinicalEvidenceRow` links evidence to an assessment and optionally to a specific alert. It records evidence type, source name/version/locator, explanatory text, payload and retrieval time.
- `AlertReviewRow` stores each reviewer decision as a separate record rather than overwriting the alert's prior review history.
- `AlertRow` retains its existing fields and adds reviewer identity and closure time.
- `AuditEventRow` captures auditable actions across patient and organization contexts.

The legacy JSON fields in assessments and alerts are retained to avoid breaking the current engine/API. The normalized evidence and snapshot tables add traceability without forcing an immediate service/API rewrite.

## 5. Relationship and deletion policy

- SQLAlchemy mapper configuration succeeds and all 33 tables can be created on SQLite.
- Patient-to-medication and patient-to-assessment relationships remain compatible with existing service code.
- Medication concept/product/ingredient, source, reconciliation, order/administration, assessment snapshot, alert evidence/review and audit links are represented by explicit foreign keys and ORM relationships.
- Historical patient data, assessment snapshots, alerts, medication changes, review decisions and audit events are not configured with destructive `delete-orphan` behavior.
- Foreign-key `RESTRICT` is used for core clinical references so referenced history cannot be deleted accidentally.
- `SET NULL` is used for selected actor references so profile deactivation/deletion does not erase the clinical event itself.
- Organization consistency is enforced for patient identifiers and encounters by composite foreign keys. The remaining tenant ownership and membership consistency policies must be completed in the authorization/RLS and migration phases; do not infer that ORM relationships alone secure tenant access.

## 6. Session and transaction lifecycle

`SessionLocal` now uses `expire_on_commit=False`, disables implicit autoflush and keeps explicit commit boundaries in existing service functions.

`get_db()` is the FastAPI request dependency. It yields one session, rolls back if an exception escapes the request and always closes the session. It intentionally does not silently commit.

`session_scope()` is an explicit unit-of-work context manager. It commits when the context exits successfully and rolls back on exceptions through `Session.begin()`.

`init_db()` remains available for local development and tests, but its docstring explicitly prohibits treating `create_all()` as a production migration strategy. The existing application startup call is not yet removed in this phase because migration rollout is Phase 2.4; it must be replaced/guarded as part of the Alembic integration before production deployment.

## 7. Verification performed

- `configure_mappers()` — passed.
- `Base.metadata.create_all()` against in-memory SQLite — passed; 33 tables created.
- Focused ORM unit tests — **5 passed**.
- Medication concept → ingredient/product → patient medication → source → reconciliation → assessment snapshot → alert → evidence/review → audit relationship smoke test — passed.
- Confidence constraint rejects values above 1 — passed.
- Existing ORM import names and original patient/assessment relationships remain present.

### Full-suite limitation

The full backend test suite could not be collected in this execution environment because the installed Python environment is missing the declared dependency `jellyfish` (`ModuleNotFoundError` from the existing medication resolver). This is an environment/dependency-installation blocker, not evidence that the full suite passed or that the clinical engine has regressed. Install the backend dependencies in the project's intended Python environment and rerun the complete suite before merging.

Ruff and mypy were not run because those tools are not installed in this execution environment.

## 8. Explicitly not claimed as complete

- No Alembic migration has been generated or applied to Supabase/PostgreSQL.
- No live PostgreSQL schema verification has been performed for these new tables.
- No Supabase Auth, JWT, RLS, Storage policy or tenant authorization integration is implemented by this ORM work.
- No clinical reference catalogue data has been imported; the new catalogue tables are schema only.
- No service/API workflow has yet been changed to write every new reconciliation, snapshot, evidence, review or audit record automatically. The ORM graph is ready for those service-layer integrations, which must be implemented and tested explicitly.
- No clinical validation or regulatory compliance claim is made.

## 9. Next step

Proceed to Phase 2.4 — Alembic migration architecture. Generate and review migrations against the actual existing PostgreSQL schema, preserve existing records, handle the Supabase `auth.users` relationship in a PostgreSQL-only migration, and test upgrade/downgrade behavior on a disposable database before applying anything to the development project.
