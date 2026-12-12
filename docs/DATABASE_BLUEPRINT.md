# MediSentry — Master PostgreSQL Database Blueprint (Phase 2.2)

**Status:** Master Blueprint Locked (Single Source of Truth for Phases 2.3–2.11)  
**Target Platform:** Supabase PostgreSQL 16 (Session Pooler · SQLAlchemy 2.0 · Alembic)  
**Standards:** UUID PKs · UTC `timestamptz` · `snake_case` plural tables · `numeric` measurements with units · `jsonb` structured context · explicit `ON DELETE` policies (never cascade-delete clinical history or audit logs) · `organization_id` tenant isolation.

---

## 1. Logical Domains (One PostgreSQL Database)
1. **Identity & Organizations**: `profiles`, `organizations`, `organization_memberships`
2. **Access Control**: `roles`, `permissions`, `role_permissions`, `patient_access`
3. **Patients & Clinical Records**: `patients`, `patient_identifiers`, `patient_conditions`, `patient_allergies`, `clinical_observations`, `patient_encounters`, `patient_care_teams`, `patient_consents`
4. **Medication Catalogue**: `medication_catalogue_versions`, `medication_ingredients`, `medication_dosage_forms`, `medication_routes`, `medication_products`, `medication_strengths`, `medication_product_ingredients`
5. **Medication Reconciliation & History**: `patient_medications`, `medication_sources`, `medication_statements`, `medication_orders`, `medication_administrations`, `medication_changes`, `medication_reconciliations`, `medication_reconciliation_items`
6. **Clinical Safety & Assessments**: `assessments`, `assessment_medications`, `assessment_patient_context`, `assessment_rule_executions`, `assessment_findings`
7. **Alerts & Clinical Review**: `alerts`, `alert_review_events`, `alert_assignments`, `alert_resolutions`, `alert_suppressions`
8. **Evidence & References**: `evidence_sources`, `clinical_references`, `reference_versions`, `clinical_rule_categories`, `clinical_rules`, `clinical_rule_versions`, `clinical_rule_evidence`, `assessment_evidence`
9. **Documents & OCR**: `documents`, `document_versions`, `document_uploads`, `document_processing_jobs`, `document_extractions`, `extracted_medications`, `document_verifications`
10. **Audit & Governance**: `audit_events`, `data_access_events`, `authentication_events`, `consent_records`, `data_retention_policies`, `security_incidents`
11. **Monitoring & Analytics**: Derived views & longitudinal comparison queries over assessments, alerts, and medication changes.

---

## 2. Master Entity Relationship Diagram

```mermaid
erDiagram
    AUTH_USERS ||--|| PROFILES : "1:1"
    ORGANIZATIONS ||--o{ ORGANIZATION_MEMBERSHIPS : "has"
    PROFILES ||--o{ ORGANIZATION_MEMBERSHIPS : "joins"
    ROLES ||--o{ ORGANIZATION_MEMBERSHIPS : "assigns"
    ROLES ||--o{ ROLE_PERMISSIONS : "grants"
    PERMISSIONS ||--o{ ROLE_PERMISSIONS : "mapped"

    ORGANIZATIONS ||--o{ PATIENTS : "owns"
    PATIENTS ||--o{ PATIENT_ACCESS : "scoped by"
    PROFILES ||--o{ PATIENT_ACCESS : "assigned"
    PATIENTS ||--o{ PATIENT_IDENTIFIERS : "identified by"
    PATIENTS ||--o{ PATIENT_CONDITIONS : "has"
    PATIENTS ||--o{ PATIENT_ALLERGIES : "has"
    PATIENTS ||--o{ CLINICAL_OBSERVATIONS : "records"
    PATIENTS ||--o{ PATIENT_ENCOUNTERS : "attends"

    MEDICATION_CATALOGUE_VERSIONS ||--o{ MEDICATION_PRODUCTS : "versions"
    MEDICATION_PRODUCTS ||--o{ MEDICATION_PRODUCT_INGREDIENTS : "contains"
    MEDICATION_INGREDIENTS ||--o{ MEDICATION_PRODUCT_INGREDIENTS : "used in"

    PATIENTS ||--o{ PATIENT_MEDICATIONS : "takes"
    MEDICATION_PRODUCTS ||--o{ PATIENT_MEDICATIONS : "resolves to"
    PATIENT_MEDICATIONS ||--o{ MEDICATION_CHANGES : "timeline"
    PATIENTS ||--o{ MEDICATION_RECONCILIATIONS : "reconciled in"

    PATIENTS ||--o{ ASSESSMENTS : "evaluated by"
    ASSESSMENTS ||--o{ ASSESSMENT_MEDICATIONS : "snapshots"
    ASSESSMENTS ||--o{ ASSESSMENT_FINDINGS : "detects"
    CLINICAL_RULE_VERSIONS ||--o{ ASSESSMENT_FINDINGS : "triggers"
    ASSESSMENTS ||--o{ ALERTS : "surfaces"
    ALERTS ||--o{ ALERT_REVIEW_EVENTS : "reviewed via"

    PATIENTS ||--o{ DOCUMENTS : "has"
    DOCUMENTS ||--o{ DOCUMENT_PROCESSING_JOBS : "processed by"
    DOCUMENT_PROCESSING_JOBS ||--o{ EXTRACTED_MEDICATIONS : "extracts"

    ORGANIZATIONS ||--o{ AUDIT_EVENTS : "logs"
    ORGANIZATIONS ||--o{ DATA_ACCESS_EVENTS : "tracks"
```

---

## 3. Data Dictionary — Identity, Organizations & Access (2.2.3)

- **`profiles`**: `id uuid PK FK -> auth.users(id) ON DELETE RESTRICT`, `display_name text NOT NULL`, `email text NULL`, `status text NOT NULL DEFAULT 'active' CHECK (status IN ('active','suspended','deactivated'))`, `created_at timestamptz NOT NULL DEFAULT now()`, `updated_at timestamptz NOT NULL DEFAULT now()`.
- **`organizations`**: `id uuid PK DEFAULT gen_random_uuid()`, `slug text NOT NULL UNIQUE`, `name text NOT NULL`, `status text NOT NULL DEFAULT 'active' CHECK (status IN ('active','suspended','archived'))`, `created_at timestamptz NOT NULL DEFAULT now()`.
- **`roles`**: `id uuid PK DEFAULT gen_random_uuid()`, `name text NOT NULL UNIQUE`, `description text NULL`, `created_at timestamptz NOT NULL DEFAULT now()`.
- **`permissions`**: `id uuid PK DEFAULT gen_random_uuid()`, `code text NOT NULL UNIQUE`, `description text NULL`.
- **`role_permissions`**: `role_id uuid FK -> roles(id) ON DELETE CASCADE`, `permission_id uuid FK -> permissions(id) ON DELETE CASCADE`, `PRIMARY KEY (role_id, permission_id)`.
- **`organization_memberships`**: `id uuid PK DEFAULT gen_random_uuid()`, `organization_id uuid NOT NULL FK -> organizations(id) ON DELETE RESTRICT`, `user_id uuid NOT NULL FK -> profiles(id) ON DELETE RESTRICT`, `role_id uuid NOT NULL FK -> roles(id) ON DELETE RESTRICT`, `status text NOT NULL DEFAULT 'active' CHECK (status IN ('invited','active','suspended','revoked'))`, `created_at timestamptz NOT NULL DEFAULT now()`, `UNIQUE (organization_id, user_id)`.
- **`patient_access`**: `id uuid PK DEFAULT gen_random_uuid()`, `organization_id uuid NOT NULL FK -> organizations(id) ON DELETE RESTRICT`, `patient_id uuid NOT NULL FK -> patients(id) ON DELETE RESTRICT`, `user_id uuid NOT NULL FK -> profiles(id) ON DELETE RESTRICT`, `access_level text NOT NULL CHECK (access_level IN ('read','write','care_lead'))`, `granted_by uuid NULL FK -> profiles(id) ON DELETE SET NULL`, `granted_at timestamptz NOT NULL DEFAULT now()`, `revoked_at timestamptz NULL`.

---

## 4. Data Dictionary — Patients & Clinical Records (2.2.4)

- **`patients`** *(evolves existing table additively)*: `id uuid PK`, `organization_id uuid NULL -> NOT NULL after backfill FK -> organizations(id) ON DELETE RESTRICT`, `created_by uuid NULL FK -> profiles(id) ON DELETE SET NULL`, `age integer NULL CHECK (age IS NULL OR (age >= 0 AND age <= 130))`, `weight_kg numeric(6,2) NULL CHECK (weight_kg IS NULL OR weight_kg > 0)`, `egfr numeric(6,2) NULL CHECK (egfr IS NULL OR egfr >= 0)`, `pregnant boolean NOT NULL DEFAULT false`, `diagnoses_json jsonb NOT NULL DEFAULT '[]'::jsonb`, `allergy_status text NOT NULL DEFAULT 'unknown' CHECK (allergy_status IN ('unknown','none_known','documented'))`, `archived_at timestamptz NULL`, `created_at timestamptz NOT NULL DEFAULT now()`, `updated_at timestamptz NOT NULL DEFAULT now()`.
- **`patient_identifiers`**: `id uuid PK`, `organization_id uuid NOT NULL FK`, `patient_id uuid NOT NULL FK ON DELETE RESTRICT`, `identifier_type text NOT NULL`, `identifier_value text NOT NULL`, `created_at timestamptz NOT NULL DEFAULT now()`, `UNIQUE (organization_id, identifier_type, identifier_value)`.
- **`patient_conditions`**: `id uuid PK`, `organization_id uuid NOT NULL FK`, `patient_id uuid NOT NULL FK ON DELETE RESTRICT`, `condition_name text NOT NULL`, `code_system text NULL`, `code text NULL`, `clinical_status text NOT NULL CHECK (clinical_status IN ('active','resolved','inactive','unknown'))`, `verification_status text NOT NULL DEFAULT 'unconfirmed'`, `source text NOT NULL`, `recorded_by uuid NULL FK -> profiles(id)`, `onset_at timestamptz NULL`, `recorded_at timestamptz NOT NULL DEFAULT now()`.
- **`patient_allergies`**: `id uuid PK`, `organization_id uuid NOT NULL FK`, `patient_id uuid NOT NULL FK ON DELETE RESTRICT`, `substance text NOT NULL`, `reaction text NULL`, `severity text NOT NULL DEFAULT 'unknown' CHECK (severity IN ('mild','moderate','severe','unknown'))`, `clinical_status text NOT NULL DEFAULT 'active'`, `verification_status text NOT NULL DEFAULT 'unconfirmed'`, `source text NOT NULL`, `recorded_by uuid NULL FK -> profiles(id)`, `recorded_at timestamptz NOT NULL DEFAULT now()`.
- **`clinical_observations`**: `id uuid PK`, `organization_id uuid NOT NULL FK`, `patient_id uuid NOT NULL FK ON DELETE RESTRICT`, `observation_type text NOT NULL`, `value_numeric numeric(10,3) NULL`, `value_text text NULL`, `unit text NULL`, `observed_at timestamptz NOT NULL`, `recorded_at timestamptz NOT NULL DEFAULT now()`, `source text NOT NULL`, `recorded_by uuid NULL FK -> profiles(id)`.
- **`patient_encounters`**, **`patient_care_teams`**, **`patient_consents`**: Scoped by `organization_id` + `patient_id` (`ON DELETE RESTRICT`), UTC `timestamptz`, and explicit status checks.

---

## 5. Data Dictionary — Medications & Reconciliation (2.2.5)

### Catalogue (Separated from Patient Meds)
- **`medication_catalogue_versions`**: `id uuid PK`, `version_tag text NOT NULL UNIQUE`, `source_name text NOT NULL`, `retrieved_at timestamptz NOT NULL`, `is_active boolean NOT NULL DEFAULT false`.
- **`medication_ingredients`**: `id uuid PK`, `canonical_name text NOT NULL UNIQUE`, `drug_class text NULL`, `renal_adjustment_flag boolean NOT NULL DEFAULT false`, `pregnancy_category text NULL`.
- **`medication_dosage_forms`**, **`medication_routes`**, **`medication_strengths`**: Normalized lookup tables (`id uuid PK`, `name/unit text NOT NULL`).
- **`medication_products`**: `id uuid PK`, `catalogue_version_id uuid NOT NULL FK`, `product_name text NOT NULL`, `is_brand boolean NOT NULL DEFAULT false`, `dosage_form_id uuid NULL FK`, `route_id uuid NULL FK`.
- **`medication_product_ingredients`**: `product_id uuid FK -> medication_products(id) ON DELETE RESTRICT`, `ingredient_id uuid FK -> medication_ingredients(id) ON DELETE RESTRICT`, `strength_id uuid NULL FK`, `PRIMARY KEY (product_id, ingredient_id)`.

### Patient Medication History, Resolution & Timeline
- **`patient_medications`** *(evolves existing table)*: `id uuid PK`, `organization_id uuid NULL -> NOT NULL after backfill FK`, `patient_id uuid NOT NULL FK ON DELETE RESTRICT`, `original_name text NOT NULL`, `normalized_name text NULL`, `strength text NULL`, `dose text NULL`, `route text NULL`, `frequency text NULL`, `status text NOT NULL DEFAULT 'unknown' CHECK (status IN ('active','discontinued','historical','held','unknown'))`, `source text NOT NULL DEFAULT 'patient'`, `verified boolean NOT NULL DEFAULT false`, `resolved_med_id text NULL`, `resolved_product_id uuid NULL FK -> medication_products(id)`, `resolution_method text NULL`, `match_confidence numeric(5,4) NULL CHECK (match_confidence IS NULL OR (match_confidence >= 0 AND match_confidence <= 1))`, `resolution_status text NOT NULL DEFAULT 'unresolved' CHECK (resolution_status IN ('matched','ambiguous','unresolved','rejected'))`, `resolution_ambiguity boolean NOT NULL DEFAULT false`, `verified_by uuid NULL FK -> profiles(id)`, `verified_at timestamptz NULL`, `effective_start date NULL`, `effective_end date NULL`, `recorded_at timestamptz NOT NULL DEFAULT now()`.
- **`medication_sources`**, **`medication_statements`** (patient-reported), **`medication_orders`** (prescribed), **`medication_administrations`** (given): Distinct tables linked to `patient_id` + `organization_id` (`ON DELETE RESTRICT`).
- **`medication_changes`**: Append-only timeline (`id uuid PK`, `patient_medication_id uuid NOT NULL FK ON DELETE RESTRICT`, `change_type text NOT NULL CHECK (change_type IN ('started','dose_changed','frequency_changed','route_changed','held','discontinued','reconciled','reinstated'))`, `previous_state jsonb NULL`, `new_state jsonb NOT NULL`, `effective_at timestamptz NOT NULL`, `recorded_at timestamptz NOT NULL DEFAULT now()`, `recorded_by uuid NULL FK -> profiles(id)`).
- **`medication_reconciliations`** & **`medication_reconciliation_items`**: Tracks reconciliation sessions and per-item clinician decisions (`confirmed`, `modified`, `discontinued`, `deferred`).

---

## 6. Data Dictionary — Safety, Assessments, Alerts & Evidence (2.2.6 & 2.2.7B)

- **`assessments`** *(evolves existing table)*: `id uuid PK`, `organization_id uuid NULL -> NOT NULL after backfill FK`, `patient_id uuid NOT NULL FK ON DELETE RESTRICT`, `triggered_by uuid NULL FK -> profiles(id)`, `reference_version text NOT NULL`, `completeness_status text NOT NULL DEFAULT 'complete' CHECK (completeness_status IN ('complete','partial_unresolved','missing_context'))`, `summary_json jsonb NOT NULL`, `unresolved_json jsonb NOT NULL DEFAULT '[]'::jsonb`, `polypharmacy_json jsonb NULL`, `disclaimer text NOT NULL`, `no_issue_statement text NOT NULL`, `created_at timestamptz NOT NULL DEFAULT now()`.
- **`assessment_medications`** & **`assessment_patient_context`**: Immutable input snapshots captured at assessment execution time so historical results remain 100% reproducible.
- **`evidence_sources`**, **`clinical_references`**, **`reference_versions`**, **`clinical_rule_categories`**, **`clinical_rules`**, **`clinical_rule_versions`**, **`clinical_rule_evidence`**, **`assessment_evidence`**: Separates external clinical evidence from MediSentry's deterministic encoded rules; never cascade-deletes rule versions.
- **`assessment_rule_executions`** & **`assessment_findings`**: Records which rules ran, clinical reasoning, confidence/uncertainty, missing context, and suggested clinician action separately from alert triage state.
- **`alerts`** *(evolves existing table)*: `id uuid PK`, `organization_id uuid NULL -> NOT NULL after backfill FK`, `assessment_id uuid NOT NULL FK ON DELETE RESTRICT`, `finding_id uuid NULL FK -> assessment_findings(id)`, `issue_type text NOT NULL`, `severity text NOT NULL CHECK (severity IN ('high','moderate','low','review_recommended','info'))`, `rule_id text NOT NULL`, `reference_version text NOT NULL`, `med_ids_json jsonb NOT NULL`, `med_names_json jsonb NOT NULL`, `match_confidences_json jsonb NOT NULL`, `uncertainty boolean NOT NULL DEFAULT false`, `patient_context_json jsonb NOT NULL DEFAULT '{}'::jsonb`, `suggested_action text NOT NULL`, `limitations text NOT NULL DEFAULT ''`, `score numeric(8,4) NOT NULL DEFAULT 0`, `title text NOT NULL DEFAULT ''`, `reasoning_json jsonb NOT NULL DEFAULT '{}'::jsonb`, `status text NOT NULL DEFAULT 'open' CHECK (status IN ('open','acknowledged','under_review','escalated','resolved','dismissed','reopened'))`, `reviewed_by uuid NULL FK -> profiles(id)`, `review_reason text NULL`, `reviewed_at timestamptz NULL`, `created_at timestamptz NOT NULL DEFAULT now()`.
- **`alert_review_events`**, **`alert_assignments`**, **`alert_resolutions`**, **`alert_suppressions`**: Append-only review history (`ON DELETE RESTRICT` — never overwrite or cascade-delete review decisions).

---

## 7. Data Dictionary — Documents, Storage & Audit Governance (2.2.7A, C, D)

### Private Supabase Storage & Documents
- **Private Buckets** (zero public access; authorized via FastAPI + RLS + short-lived signed URLs):
  - `clinical-documents`, `prescription-uploads`, `clinical-exports`.
- **Tables**: `documents` (`id`, `organization_id`, `patient_id`, `bucket`, `object_path`, `mime_type`, `byte_size`, `sha256`), `document_versions`, `document_uploads`, `document_processing_jobs` (`status`, `engine`), `document_extractions`, `extracted_medications` (`raw_text`, `confidence`, `candidate_product_id`, `verification_status`), `document_verifications` (`verified_by`, `verified_at`, `corrections_json`).
- **Rule**: OCR output never auto-creates a `patient_medications` row without human verification.

### Append-Only Governance & Audit
- **`audit_events`**: `id uuid PK DEFAULT gen_random_uuid()`, `organization_id uuid NULL FK`, `actor_user_id uuid NULL FK`, `action text NOT NULL`, `resource_type text NOT NULL`, `resource_id text NULL`, `occurred_at timestamptz NOT NULL DEFAULT now()`, `request_id text NULL`, `ip_address inet NULL`, `outcome text NOT NULL CHECK (outcome IN ('success','denied','error'))`, `metadata jsonb NOT NULL DEFAULT '{}'::jsonb`.
- **`data_access_events`**: Tracks sensitive patient-data reads and exports separately from mutations.
- **`authentication_events`**, **`consent_records`**, **`data_retention_policies`**, **`security_incidents`**: Append-only governance tables with no delete/update API for ordinary app roles; no secrets, tokens, or unnecessary PHI in `metadata`.

---

## 8. Indexes, RLS Matrix & Additive Migration Plan (2.2.8)

### Key Composite Indexes
- `organization_memberships (organization_id, user_id)`
- `patients (organization_id, created_at DESC)`
- `patient_identifiers (organization_id, identifier_type, identifier_value)`
- `patient_access (patient_id, user_id)` and `(user_id, patient_id)` where `revoked_at IS NULL`
- `patient_medications (patient_id, status)`
- `clinical_observations (patient_id, observation_type, observed_at DESC)`
- `assessments (patient_id, created_at DESC)`
- `alerts (organization_id, status, created_at DESC)` and `(assessment_id, severity)`
- `alert_review_events (alert_id, occurred_at DESC)`
- `audit_events (organization_id, occurred_at DESC)`
- `document_processing_jobs (status, created_at)`

### RLS & Authorization Defense-in-Depth
1. **FastAPI**: Verifies Supabase JWT (`sub`) + checks `organization_memberships`, `role_permissions`, and `patient_access`.
2. **PostgreSQL RLS**: Deny-by-default on all tenant/clinical tables; policies require active membership in `organization_id` and active `patient_access` where scoped; connection role tested explicitly (`FORCE ROW LEVEL SECURITY` verified so privileged roles don't silently bypass).
3. **Safe Migration Path (Phases 2.3–2.4)**:
   - Baseline existing 4 tables (`patients`, `patient_medications`, `assessments`, `alerts`) in Alembic.
   - Add new identity/org/clinical/governance tables and nullable `organization_id` / actor columns.
   - Backfill synthetic dev records into one default organization, validate row counts, then enforce `NOT NULL` and enable RLS after Phase 2.5+ auth is wired.
