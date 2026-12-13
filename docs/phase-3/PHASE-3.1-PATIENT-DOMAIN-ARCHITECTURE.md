# MediSentry Phase 3.1 — Patient Domain Architecture & Workflow Design

**Status:** Proposed implementation contract for Phase 3.2 onward  
**Parent architecture:** Existing Phase 2 ORM, Supabase Auth, organization RBAC, patient-level grants, PostgreSQL RLS, audit-event and private-document foundations  
**Design principle:** One connected patient workspace backed by one coherent patient domain—not isolated forms and CRUD endpoints.

## 1. Architecture goals

The Patient Workspace is the longitudinal clinical record that connects identity, clinical context, medication history, reconciliation, documents and safety assessments.

It must provide:

- A stable patient record within an organization.
- Structured, source-attributed clinical facts with verification state and time.
- A medication history that preserves both current state and prior changes.
- A reconciliation process that compares what the patient reports with the current record and records a clinician's decisions.
- Consistent authorization and audit behavior across all patient data.
- A frontend that reflects server state and never treats local UI state as the source of truth.
- A stable contract for Phase 4 medication identity and Phase 5 safety evaluation.

## 2. Domain boundaries and source of truth

### 2.1 Patient aggregate

`PatientRow` is the root of the patient workspace. It owns the organization relationship, record lifecycle and stable identity. Child clinical records reference the patient and carry organization attribution for tenant isolation.

The patient aggregate includes:

- Identity/profile and organization-scoped identifiers.
- Conditions/diagnoses.
- Allergies and allergy knowledge state.
- Clinical observations.
- Encounters and care-team assignments.
- Medication records, source records and medication changes.
- Reconciliation sessions and their items.
- Patient documents and consent records.
- Assessment history (linked, not embedded as mutable patient state).

### 2.2 Canonical data rules

- Structured `PatientConditionRow` records become the canonical diagnosis/condition source. Legacy `diagnoses_json` remains a compatibility field only during migration and is not independently edited by new UI flows.
- `PatientAllergyRow` records plus `PatientRow.allergy_status` jointly represent allergy knowledge. `unknown`, `no_known_allergies` and `known_allergies` are distinct clinical states.
- `ClinicalObservationRow` is the canonical source for time-varying measurements. Patient-level `weight_kg` and `egfr` should be treated as compatibility/current-summary projections until the assessment adapter selects the appropriate observation.
- `PatientMedicationRow` represents a medication statement on the patient's medication list. It is not synonymous with a prescription order or a medication administration.
- `MedicationSourceRow` records provenance; `PatientMedicationRow.source_id` links the statement to its source. Existing `source` string remains compatibility data until all callers migrate.
- `MedicationChangeRow` records each clinically meaningful state change. It is append-only history; it does not replace the current medication row.
- Reconciliation session/items capture what was reported and what the reviewer decided. Applying decisions updates medication statements and creates change/audit records in one transaction.
- Medication concept/product identity is resolved through Phase 4. Phase 3 stores raw reported identity and current resolver evidence without pretending an uncertain match is confirmed.

## 3. Patient lifecycle and ownership

### 3.1 Lifecycle

Recommended lifecycle:

`active` → `archived` → `restored`

Archive is a reversible operational state, not deletion. Archived patients are excluded from the default active registry and normal new-workflow creation, but authorized users can retrieve the record for continuity, audit and restoration. Historical assessments, medications, documents and audit events remain intact.

Do not introduce a destructive patient delete endpoint for ordinary users.

### 3.2 Ownership and access

- Every newly created patient belongs to exactly one active organization.
- The creating clinician is recorded as creator and receives an explicit care-lead grant plus active care-team assignment according to existing Phase 2 semantics.
- Organization membership alone does not imply access to all patients.
- Every patient read/write requires an active organization membership and the necessary patient-level grant or care-team assignment.
- Reviewer access remains read-only unless a separately authorized permission is explicitly designed.
- Patient transfer between organizations is not part of the normal Phase 3 workflow; it requires a dedicated audited administrative workflow and must not be simulated by changing `organization_id` casually.

### 3.3 Identity and duplicate handling

Patient identity should be privacy-minimized. Use a display name and date-of-birth where the product needs them, plus optional organization-scoped identifiers. Avoid collecting national identity numbers or unrelated sensitive attributes for the hackathon prototype.

Duplicate detection should be a review aid, not an automatic merge. Candidate matches must be visible to an authorized user; merging records is out of scope for Phase 3 unless separately designed with a full provenance-preserving merge workflow.

## 4. Clinical context model

Each clinical fact should carry, where applicable:

- Value/code and terminology system.
- Clinical status and verification status.
- Source (patient, clinician, imported record, external document, etc.).
- Effective/observed time and recorded time.
- Recording actor.
- Optional encounter association.

### 4.1 Conditions

Conditions are structured records. Support active, resolved, inactive and unknown status. Do not infer diagnosis codes from free text without a verified terminology mapping. Free-text entry remains possible and visibly un-coded.

### 4.2 Allergies

The allergy knowledge state is explicit:

- `unknown`: allergy history has not been established or cannot be confirmed.
- `no_known_allergies`: a clinician has explicitly reviewed and documented no known allergies.
- `known_allergies`: one or more allergy records are present.

Each allergy statement includes substance, optional reaction, severity, clinical status, verification status, source, actor and recorded time. Removing an allergy from the active list must preserve its history/status rather than erase it.

### 4.3 Observations

Observations are time-stamped facts, not mutable profile fields. Validate value type and units by observation type. For a derived current value (e.g. latest weight or eGFR), select the most recent valid observation under an explicit freshness policy and show the observation date/source. If no valid value exists, return unknown—not a guessed value.

Pregnancy status should be represented as a time-bound clinical observation/status rather than a timeless Boolean in the long-term domain. Keep the existing Boolean as a compatibility projection until the assessment adapter is migrated.

### 4.4 Encounters

Encounters group related clinical activity and may link a clinician, date/time, type and status. A patient can have clinical facts outside a formal encounter; encounter linkage is optional where the source does not provide it.

## 5. Medication lifecycle and history

### 5.1 Medication statement fields

The patient medication statement should preserve:

- Raw/original medication name exactly as reported.
- Optional normalized display name and Phase 4 concept reference.
- Strength, dose instructions, route and frequency as entered/verified.
- Clinical status: `active`, `discontinued`, `on_hold`, `historical`, `unknown` (final allowed values must be consistently applied across API, ORM and frontend).
- Source type and linked source record.
- Effective start/end dates or timestamps.
- Verification state, verifying actor and verification time.
- Prescriber/recording actor when available.
- Created/updated timestamps.

Do not treat a `resolved_med_id` string as equivalent to a confirmed catalogue concept. Preserve raw text and resolver evidence even when no concept is linked.

### 5.2 Status transitions

- New reported medication defaults to `unknown` or an explicitly supplied state; it must not default to active without evidence.
- A clinician may confirm active, discontinue, place on hold or classify historical with a reason and effective date.
- Discontinuation updates current status and creates a `MedicationChangeRow`; it does not delete the statement.
- Restarting a previously discontinued medicine should be represented as a new clinically meaningful state transition with history, not erasure of the discontinuation event.
- Changes to dose/route/frequency create a before/after change record.
- `verified=true` can only be set through an explicit verification action that records actor/time and what was verified.

### 5.3 Effective time versus record time

Maintain both:

- **Effective time:** when the medication state was true in the patient's clinical history.
- **Recorded time:** when MediSentry learned or stored that information.

This supports late-arriving information and corrections without rewriting history. Date-only fields may be appropriate for medication start/end dates; event timestamps should be timezone-aware.

## 6. Medication source and provenance

A source record should identify how the medication statement entered the system, for example:

- Patient/caregiver report.
- Clinician-entered history.
- Prescription/document extraction (future Phase 8).
- External medication list/import.
- Discharge summary or encounter document.

Store source label, captured-by actor, capture time, optional encounter/document link and source-specific notes. Do not store unnecessary document contents in the source row; link to the secured document metadata where applicable.

## 7. Medication reconciliation workflow

### 7.1 Purpose

Reconciliation compares the patient's reported medication information with the existing medication statements. It is a review and decision workflow—not an automatic merge and not an assertion that the medication list is complete.

### 7.2 Session state machine

Recommended states:

- `draft`: session created, collection/review has not started.
- `in_progress`: medication statements are being captured and compared.
- `needs_review`: one or more items remain ambiguous, unresolved or require clinician decision.
- `completed`: reviewer has completed required decisions and explicitly acknowledged completeness limitations.
- `cancelled`: session abandoned with reason; retained for audit/history.

Allowed transitions:

- `draft` → `in_progress` or `cancelled`.
- `in_progress` → `needs_review`, `completed` (only if completion requirements pass), or `cancelled`.
- `needs_review` → `in_progress`, `completed` (only if requirements pass), or `cancelled`.
- `completed` and `cancelled` are terminal for that session; a new reconciliation creates a new session.

Reopening a completed session should not silently mutate the historical result. If correction is required, create a follow-up session or explicit amendment event.

### 7.3 Reconciliation item decisions

Supported decisions:

- `continue`: keep an existing medication statement active/current.
- `start`: create a new medication statement from a reported medication.
- `stop`: discontinue an existing medication statement.
- `change`: update an existing statement with before/after history.
- `duplicate`: mark the reported entry as a duplicate of another item; do not delete source evidence.
- `not_taking`: record that the patient reports not taking it; preserve the statement and reason.
- `unable_to_verify`: preserve uncertainty and require follow-up where appropriate.
- `unreviewed`: initial state only; blocks completion when unresolved.

Each item stores raw reported name/details, match status/confidence/method, linked current medication if any, decision, reason, reviewer and review time. Low-confidence or ambiguous medication identity must not be silently auto-confirmed.

### 7.4 Completion gates

A session can be completed only when:

1. Every item has an explicit decision or a documented permitted unresolved outcome.
2. Required high-risk/ambiguous items are reviewed by an appropriately authorized clinician.
3. All `start`, `stop` and `change` decisions have been applied successfully.
4. Each applied medication change and its audit event are committed in the same transaction.
5. The reviewer acknowledges that the list may still be incomplete and records limitations.

Completion means the reconciliation workflow was performed—not that the patient's medication list is guaranteed complete or clinically safe.

### 7.5 Transaction behavior

Applying a reconciliation is an atomic service operation:

- Lock/check session state and version.
- Validate patient access and all item links.
- Validate decisions and required reasons.
- Apply medication changes.
- Append `MedicationChangeRow` records.
- Update reconciliation item review metadata.
- Append patient/medication/reconciliation audit events.
- Mark session completed and set actor/time/limitations acknowledgement.
- Commit once; on any failure, roll back the entire operation.

Protect against duplicate submission using idempotency/request identifiers or a session version/state guard.

## 8. API contract design

All routes are under `/patients/{patient_id}` unless stated otherwise. Exact schemas and pagination shape will be implemented in Phase 3.2+ and versioned with the frontend Zod contracts.

### 8.1 Registry and profile

- `GET /patients?query=&status=&cursor=&limit=` — authorized, paginated registry/search.
- `POST /patients` — create patient and creator access in one transaction.
- `GET /patients/{id}` — profile summary and linked-resource counts/summary.
- `PATCH /patients/{id}` — update permitted profile fields with optimistic concurrency.
- `POST /patients/{id}/archive` and `/restore` — lifecycle operations; no hard delete.
- `GET /patients/{id}/timeline` — chronological patient activity projection.

### 8.2 Clinical context

- `GET|POST /patients/{id}/conditions`; `PATCH /patients/{id}/conditions/{condition_id}`.
- `GET|POST /patients/{id}/allergies`; `PATCH /patients/{id}/allergies/{allergy_id}`.
- `PUT /patients/{id}/allergy-status` — explicit knowledge-state update.
- `GET|POST /patients/{id}/observations`.
- `GET|POST /patients/{id}/encounters`; `PATCH /patients/{id}/encounters/{encounter_id}`.

### 8.3 Medication statements

- `GET|POST /patients/{id}/medications`.
- `GET /patients/{id}/medications/{medication_id}`.
- `PATCH /patients/{id}/medications/{medication_id}` — validated state transition, not arbitrary field mutation.
- `POST /patients/{id}/medications/{medication_id}/verify`.
- `GET /patients/{id}/medications/{medication_id}/history`.
- `GET /patients/{id}/medication-changes`.

### 8.4 Reconciliation

- `GET|POST /patients/{id}/reconciliations`.
- `GET /patients/{id}/reconciliations/{session_id}`.
- `POST /patients/{id}/reconciliations/{session_id}/items`.
- `PATCH /patients/{id}/reconciliations/{session_id}/items/{item_id}`.
- `POST /patients/{id}/reconciliations/{session_id}/start`.
- `POST /patients/{id}/reconciliations/{session_id}/complete`.
- `POST /patients/{id}/reconciliations/{session_id}/cancel`.

The existing patient-access grant/revoke and document routes remain intact.

## 9. Authorization matrix

| Operation | Required capability | Patient-level access |
|---|---|---|
| Registry/detail/timeline read | `patient.read` | read |
| Patient create | `patient.create` | new patient; creator grant in same transaction |
| Profile/clinical-context write | `patient.update` | write |
| Medication create/update/verify | `patient.update` | write |
| Reconciliation create/edit/complete | `patient.update` | write |
| Patient access grant/revoke | `patient.update` plus existing manage-level patient grant | manage |
| Clinical review-only user | existing read/review permissions | read only; no medication mutations |

Every service method must receive an authorization context or a deliberately scoped internal context. Never expose a raw unscoped repository function through an API route.

## 10. Service and transaction architecture

Keep route handlers thin. Introduce focused domain services rather than growing `assessment_service.py` into a general patient monolith:

- `patient_service`: registration, profile, archive/restore, registry/search, summary.
- `clinical_context_service`: conditions, allergies, observations and encounters.
- `medication_service`: medication statements, verification, lifecycle and history.
- `reconciliation_service`: sessions, items, transitions, apply/complete/cancel.
- `patient_timeline_service`: chronological projection from source records and audit-safe events.
- `assessment_service`: remains responsible for building the assessment input and running/persisting assessments.

Shared infrastructure:

- Existing SQLAlchemy session and Alembic migration system.
- Existing authorization dependencies and patient access predicates.
- Existing `record_event`/`AuditEventRow` with domain-specific event names.
- Pydantic request/response schemas and frontend Zod mirrors.
- Explicit transaction ownership at service boundary; avoid helper functions committing midway through a multi-step workflow.

## 11. Assessment-engine integration contract

The safety engine should consume a stable patient snapshot assembled by an adapter, not query ORM rows directly.

The adapter should:

- Select relevant active/unknown medication statements according to explicit inclusion rules.
- Preserve unresolved medication names and resolver confidence/ambiguity.
- Include structured diagnoses/conditions and relevant allergy/context facts.
- Select the latest valid eGFR/weight/other observations using documented freshness and source rules.
- Include pregnancy context only when current and sufficiently verified; otherwise pass unknown/uncertain context.
- Record which source records and timestamps informed the assessment snapshot.
- Keep the existing `Patient` domain schema/API behavior compatible during migration.

Do not let an empty or incomplete patient context produce an unqualified “safe” result. The existing no-issue disclaimer that the medication list may be incomplete must remain.

## 12. Frontend architecture

The Patient Workspace should be a single connected experience with clear sections:

1. Patient registry: search, filters, pagination, active/archived states and create action.
2. Patient header: identity, record status, organization-scoped identifier and high-level context freshness.
3. Overview: clinical summary, allergy knowledge state, active medication count, recent encounters and recent assessments.
4. Clinical context: conditions, allergies and observations with source/verification/time.
5. Medications: active, on-hold, discontinued, historical and unknown groupings; add/edit/verify/discontinue actions; history drawer/timeline.
6. Reconciliation: session status, reported list, matching uncertainty, decisions, reviewer attribution and completion limitations.
7. History: encounters, medication changes, documents and assessments in chronological order.

Frontend rules:

- React Query server state is authoritative; invalidate affected patient, registry, timeline and assessment query keys after mutations.
- Every mutation has pending, success, validation, authorization and network-error states.
- Destructive or clinically meaningful transitions require explicit confirmation and reason where appropriate.
- Do not show controls the current role cannot use, but always enforce permissions on the backend.
- Use accessible labels, keyboard navigation and responsive layouts.
- Show unknown/unverified/incomplete states distinctly from negative/confirmed states.

## 13. Phase 3 delivery sequence

The approved batching strategy is three subphases at a time where possible:

- **Batch 1:** 3.0 audit, 3.1 architecture, 3.2 patient registration and identity.
- **Batch 2:** 3.3 profile/workspace, 3.4 clinical context, 3.5 history/encounters.
- **Batch 3:** 3.6 medication management, 3.7 lifecycle/provenance, 3.8 reconciliation foundation.
- **Batch 4:** 3.9 reconciliation completion/synchronization, 3.10 frontend integration, 3.11 security/audit hardening.
- **Batch 5:** 3.12 end-to-end integration, testing and acceptance.

A batch may take longer if correctness requires it. The master Phase 3–11 roadmap remains unchanged.

## 14. Phase 3 acceptance criteria

Phase 3 is complete only when an authorized clinician can:

1. Register and find a patient in the correct organization.
2. Open a meaningful patient profile and view current plus historical clinical context.
3. Add/update conditions, allergies and observations with source, verification and timestamps.
4. Create, edit, verify, hold and discontinue medication statements without losing history.
5. Start a reconciliation, capture reported medications, resolve/retain ambiguity, record decisions and complete with limitations acknowledged.
6. See all applied changes reflected in the patient workspace and medication timeline.
7. Run an assessment using a consistent patient snapshot after medication/context updates.
8. Be prevented from accessing another user's unauthorized patient or mutating records without permission.
9. Trace clinically meaningful changes to an actor, timestamp and audit event.

All workflows must pass backend unit/API tests, PostgreSQL RLS tests, migration checks, frontend typecheck/build and representative end-to-end tests. No phase is declared complete solely because the UI renders.
