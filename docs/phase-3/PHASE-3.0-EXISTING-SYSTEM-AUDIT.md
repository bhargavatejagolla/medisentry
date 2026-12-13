# MediSentry Phase 3.0 — Existing System Audit & Gap Analysis

**Repository audited:** `bhargavatejagolla-medisentry-aa9d6bd`  
**Repository commit/archive identity:** `aa9d6bd` / archive root `aa9d6bdf2978af918964d6c14eed5789a0cfca6e`  
**Audit scope:** patient ORM, related clinical/medication ORM, API/services, frontend patient registry/detail, authorization/RLS, audit integration, migrations and available tests.  
**Audit mode:** static source inspection plus executable focused tests. No live Supabase or production data was accessed.

## 1. Executive finding

The repository has a substantial Phase 2 foundation and the right broad domain entities to support Phase 3. It is **not yet a complete patient workspace**. Patient registration and retrieval are implemented in a minimal form; most of the clinical and medication data structures are currently persistence foundations rather than end-to-end product workflows. The next work should connect the existing models through explicit services, API contracts, authorization checks, audit events and dynamic frontend workflows.

The correct strategy is an incremental extension of the current architecture. Do not replace the ORM package, authentication, organization membership, patient-level access, RLS or audit foundation.

## 2. Existing implementation inventory

### 2.1 ORM and relationships

Existing patient-domain models in `backend/app/db/models/patient.py`:

- `PatientRow`: organization, creator, age, weight, eGFR, pregnancy flag, legacy `diagnoses_json`, allergy knowledge state and archive timestamp.
- `PatientIdentifierRow`: organization-scoped identifier type/value and patient link.
- `PatientConditionRow`: condition name/code, clinical and verification status, source and timestamps.
- `PatientAllergyRow`: substance, reaction, severity, clinical and verification status, source and timestamps.
- `ClinicalObservationRow`: typed numeric/text observation, unit, observed/recorded timestamps and source.
- `PatientEncounterRow`: encounter type, start/end and clinician.
- `PatientCareTeamRow`: patient/user assignment, role label and active state.
- `PatientConsentRow`: consent status and related metadata.
- `PatientDocumentRow`: private document metadata and storage object reference.

Existing medication-domain models in `backend/app/db/models/medication.py`:

- Catalogue foundations: `MedicationCatalogueVersionRow`, `MedicationIngredientRow`, `MedicationConceptRow`, `MedicationConceptIngredientRow`, `MedicationProductRow`.
- `MedicationSourceRow`: source provenance record.
- `PatientMedicationRow`: entered name, strength, dose, route, frequency, status, source, verification and resolver fields.
- `MedicationReconciliationSessionRow` and `MedicationReconciliationItemRow`: reconciliation session and decision-item foundations.
- `MedicationChangeRow`: previous/new state JSON and effective/recorded timestamps.
- `MedicationOrderRow` and `MedicationAdministrationRow`: additional clinical medication concepts.

Safety and audit foundations:

- `AssessmentRow`, `AssessmentMedicationSnapshotRow`, `AlertRow`, `ClinicalEvidenceRow`, `AlertReviewRow`.
- `AuditEventRow` is append-only at the database hardening layer.

Relationships already present include patient-to-medications, patient-to-conditions, patient-to-allergies, patient-to-observations, patient-to-assessments, medication-to-catalogue-concept/source and reconciliation-session-to-items. Not all foreign-key-linked entities expose ORM navigation relationships, and the API does not yet use all these relationships.

### 2.2 Patient API and service layer

`backend/app/api/patients.py` currently exposes:

- `GET /patients` — list authorized patients.
- `POST /patients` — create a patient with age/weight/eGFR/pregnancy, free-text diagnoses and an initial medication list.
- `GET /patients/{patient_id}` — retrieve a patient and medication list.
- `POST /patients/{patient_id}/access` and `DELETE /patients/{patient_id}/access/{user_id}` — grant/revoke patient access.

`backend/app/services/assessment_service.py` currently owns patient serialization, create/list/get and the assessment lifecycle. Patient creation invokes the existing medication resolver and creates initial medication rows. Patient listing/detail load medication rows. The same service also runs/persists assessments and serializes assessment data.

The patient router has no dedicated update/archive endpoint and no dedicated APIs for identifiers, conditions, allergies, observations, encounters, medication CRUD, medication history or reconciliation sessions/items/completion.

### 2.3 Frontend

Existing patient screens:

- `frontend/app/patients/page.tsx`: fetches and displays a table with opaque record ID, age, eGFR, pregnancy flag, medication count and free-text diagnoses. Empty state encourages loading sample data. There is no visible create-patient workflow, search/filter, pagination or archive view.
- `frontend/app/patients/[id]/page.tsx`: displays age/context, medication table, document component, assessment history and run-assessment action. It does not yet expose editable demographics, condition/allergy/observation/encounter panels, medication CRUD or reconciliation.
- `frontend/lib/api.ts` contains list/get/create patient methods, but no patient-domain mutation methods for the missing workflows.
- `frontend/lib/schemas.ts` describes the legacy compact patient payload and does not represent the richer patient profile/clinical domain.

The existing frontend is connected to the authenticated API client, active-organization header and React Query. Phase 3 should preserve these conventions and extend query keys, schemas, invalidation and error/loading states consistently.

## 3. Authorization, RLS and audit findings

### 3.1 Existing strengths

- API dependencies require an authenticated user, active organization and permission.
- Patient access is separate from organization membership; organization administrators do not automatically receive access to every patient.
- `patient_access_exists` checks active organization membership plus an explicit grant or active care-team assignment.
- Patient-level access is applied to list/detail and assessment flows.
- PostgreSQL RLS migration `0004_patient_access_rls` enables and forces RLS on sensitive tables and defines patient/assessment/alert access helper functions.
- Migration `0005_storage_audit_hardening` hardens patient-document storage and audit-event immutability.
- The current patient creation service creates an explicit creator grant and care-team assignment when an authorization context is supplied.

### 3.2 Phase 3 security work still required

- Every new patient, condition, allergy, observation, encounter, medication and reconciliation endpoint must use the same active organization + patient-level authorization boundary.
- New service queries must not rely on a frontend-hidden control for access control.
- Every child write must verify that the child belongs to the authorized patient and active organization.
- Initial creator grant/care-team creation should produce the same traceable audit semantics as later permission changes.
- Patient registration, profile edits, clinical-context edits, medication changes, reconciliation decisions and completion need audit events written in the same database transaction as the clinical change.
- The PostgreSQL RLS integration test is environment-dependent. A green SQLite test suite does not prove PostgreSQL RLS behavior.
- Composite organization/patient consistency should be enforced at the database boundary where appropriate, not only by application checks.

## 4. Identified gaps and design risks

| Area | Current state | Gap / risk | Phase 3 response |
|---|---|---|---|
| Patient identity | Patient row has no display name, DOB or stable demographic identity fields | A registry cannot identify people meaningfully; age alone is not a durable demographic fact | Define privacy-minimized identity/profile contract and organization-scoped identifiers; derive age from DOB when DOB is collected |
| Patient lifecycle | `archived_at` exists | No API/UI lifecycle operation or archive visibility rules | Add explicit archive/restore semantics; do not hard-delete clinical history |
| Diagnoses | `diagnoses_json` plus `patient_conditions` table | Two sources of truth; assessment currently reads JSON | Make structured conditions canonical and add a compatibility projection/transition so the safety engine receives consistent context |
| Allergies | Allergy table and patient `allergy_status` exist | No endpoints/UI; unknown vs no-known vs known needs careful transitions | Implement explicit allergy knowledge state and allergy record workflow; never infer “no known allergies” from an empty list |
| Observations | Typed observation model exists | No APIs/UI or validation for observation type/unit/time/source | Define typed observation catalog/validation and latest-value selection rules |
| Encounters | Encounter model exists | No navigation/API/UI; encounter lifecycle is thin | Add encounter service and timeline linkage without making encounters mandatory for every action |
| Medication CRUD | Medication rows exist; create-on-registration only | No dedicated CRUD endpoints/UI; status and source validation incomplete | Implement service/API lifecycle operations and immutable change history |
| Medication dates | Domain input has `start_date`/`end_date`, but ORM row has no matching date columns | Data accepted by input schema may be discarded and cannot support accurate history | Add explicit effective start/end fields and distinguish clinical effective time from system recorded time |
| Medication source | String `source` and `MedicationSourceRow` both exist | Provenance duplicated and source record is not fully connected | Establish a single structured source/provenance contract while preserving compatibility fields during migration |
| Medication identity | Resolver fields and catalogue concepts coexist | `resolved_med_id` string and `concept_id` UUID can diverge | Define canonical mapping/compatibility rules; Phase 4 owns authoritative normalization and catalogue matching |
| Medication status | Status string has no database check constraint in the inspected model | Invalid or inconsistent states can enter the database | Define allowed lifecycle states and enforce in request schema, service transition rules and DB constraint |
| Reconciliation | Session/item/change models exist | No API, service or frontend workflow | Implement explicit state machine, decision validation, transactional synchronization and preserved uncertainty |
| Audit | Audit infrastructure and auth/document/access events exist | Core patient/clinical/medication operations are not consistently audited | Add transactional domain audit events with safe, non-excessive details |
| Patient list | Simple table, no pagination/search/create UI | Not a usable operational registry at scale | Add search, filters, pagination and registration flow backed by API query parameters |
| Patient detail | Basic context + medications + documents + assessment history | No clinical workspace navigation or editable sections | Build connected profile tabs/sections and real mutation workflows |
| Test coverage | ORM/security tests exist; basic patient assessment integration test exists | No patient CRUD, clinical context, medication lifecycle or reconciliation API/E2E tests | Add service, API, authorization, migration and browser workflow coverage |

## 5. Baseline test results

Executed from the extracted archive using the available runtime:

- Focused ORM, clinical ORM, patient-access, authorization, audit/storage and Alembic migration tests: **29 passed**.
- Full `pytest -q`: test collection stopped with **4 import errors** because `jellyfish` is not installed in this audit runtime. `jellyfish>=1.1` is declared in `backend/pyproject.toml`; this is an environment dependency gap, not evidence of a failing application test.
- The repository contains `tests/integration/test_postgres_rls.py`; live PostgreSQL RLS behavior was not exercised in this audit because no RLS test database credentials were supplied.
- No frontend build/typecheck was run in this audit container; frontend dependencies/build environment were not installed as part of this inspection.
- No live Supabase data, auth flow or production database was modified.

The user's prior local verification report recorded 57 backend tests passing with one PostgreSQL RLS integration test skipped, plus mypy and frontend typecheck/build passing. That report is retained as user-reported verification; the results above are the independently reproduced checks from this archive/runtime.

## 6. Phase 3 implementation constraints

1. Preserve the existing authentication, organization membership, patient grants, RLS and document-security foundation.
2. Do not create a second patient or medication domain model in parallel with the existing ORM.
3. Keep assessment compatibility while moving clinical context to structured records; avoid a silent breaking change to the engine's `Patient` input.
4. Medication catalogue normalization and advanced matching remain Phase 4 responsibilities.
5. Clinical safety rule authoring/evaluation remains Phase 5 responsibility.
6. Do not mark a medication verified solely because it was entered or matched; verification must be an explicit, attributable action.
7. Do not interpret an empty allergy list or an incomplete medication list as evidence of safety.
8. Preserve discontinued/historical medication records and their change history.
9. All multi-row clinical writes and their audit events must commit or roll back together.
10. No clinical record hard-delete through ordinary workspace flows.

## 7. Phase 3.0 exit decision

**Audit outcome: PASS WITH IMPLEMENTATION GAPS IDENTIFIED.** The architecture foundation is reusable. The patient workspace itself remains incomplete. The critical design work before coding is to define canonical patient identity/context, medication lifecycle/provenance, reconciliation state transitions, API contracts and authorization/audit requirements. These decisions are captured in `PHASE-3.1-PATIENT-DOMAIN-ARCHITECTURE.md`.
