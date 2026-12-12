# MediSentry — PostgreSQL Schema Architecture (Phase 2.2 · Batch 1: 2.2.1–2.2.4)

**Status:** Blueprint Locked for Review (No tables created yet — additive Alembic migrations follow Batch 2)  
**Target Platform:** Supabase PostgreSQL 16 (Session Pooler + SQLAlchemy 2.0 + Alembic)  
**Standards:** UUID primary keys · `timestamptz` (UTC) · `snake_case` plural tables · explicit FKs & delete policies · `organization_id` tenant isolation · longitudinal clinical provenance.

---

## 2.2.1 — Database Domain & Requirements Mapping

| Domain | Tables in Batch 1 / Batch 2 | Responsibility |
|---|---|---|
| **Identity** | `profiles` (linked to `auth.users`) | Clinician/staff/patient application identity |
| **Organizations** | `organizations` | Clinics, hospitals, and workspaces |
| **Access Control** | `organization_memberships`, `roles`, `permissions`, `role_permissions`, `patient_access` | RBAC and explicit clinician-to-patient access |
| **Patients & Clinical** | `patients`, `patient_identifiers`, `patient_conditions`, `patient_allergies`, `clinical_observations`, `patient_encounters`, `patient_care_teams`, `patient_consents` | Demographics, longitudinal clinical context, provenance |
| **Medications & Safety** *(Batch 2)* | `patient_medications`, `assessments`, `alerts`, `clinical_reviews` | Medication history, resolution, deterministic safety findings |
| **Documents & Governance** *(Batch 2)* | `prescription_documents`, `audit_events` | Private Storage metadata, append-only audit log |

---

## 2.2.2 — Entity Relationship Architecture (Batch 1)

```mermaid
erDiagram
    AUTH_USERS ||--|| PROFILES : "1:1 identity"
    ORGANIZATIONS ||--o{ ORGANIZATION_MEMBERSHIPS : "has"
    PROFILES ||--o{ ORGANIZATION_MEMBERSHIPS : "joins"
    ROLES ||--o{ ORGANIZATION_MEMBERSHIPS : "assigns"
    ROLES ||--o{ ROLE_PERMISSIONS : "grants"
    PERMISSIONS ||--o{ ROLE_PERMISSIONS : "mapped"

    ORGANIZATIONS ||--o{ PATIENTS : "owns"
    PATIENTS ||--o{ PATIENT_ACCESS : "scoped by"
    PROFILES ||--o{ PATIENT_ACCESS : "granted to"
    ORGANIZATIONS ||--o{ PATIENT_ACCESS : "contains"

    PATIENTS ||--o{ PATIENT_IDENTIFIERS : "identified by"
    PATIENTS ||--o{ PATIENT_CONDITIONS : "has"
    PATIENTS ||--o{ PATIENT_ALLERGIES : "has"
    PATIENTS ||--o{ CLINICAL_OBSERVATIONS : "records"
    PATIENTS ||--o{ PATIENT_ENCOUNTERS : "attends"
    PATIENTS ||--o{ PATIENT_CARE_TEAMS : "cared by"
    PATIENTS ||--o{ PATIENT_CONSENTS : "governs"
```

---

## 2.2.3 — Identity & Organization Data Dictionary

### 1. `profiles`
Application-level user profile linked 1:1 to Supabase `auth.users(id)` (never duplicates passwords or auth tokens).

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `uuid` | `PRIMARY KEY`, FK → `auth.users(id) ON DELETE RESTRICT` | Matches Supabase Auth `sub` |
| `display_name` | `text` | `NOT NULL` | Clinician/operator display name |
| `email` | `text` | `NULL` | Cached display email (non-authoritative) |
| `status` | `text` | `NOT NULL DEFAULT 'active' CHECK (status IN ('active','suspended','deactivated'))` | Account lifecycle |
| `created_at` | `timestamptz` | `NOT NULL DEFAULT now()` | UTC |
| `updated_at` | `timestamptz` | `NOT NULL DEFAULT now()` | UTC |

### 2. `organizations`
| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `uuid` | `PRIMARY KEY DEFAULT gen_random_uuid()` | Tenant key |
| `slug` | `text` | `NOT NULL UNIQUE` | URL-safe clinic identifier |
| `name` | `text` | `NOT NULL` | Clinic/hospital name |
| `status` | `text` | `NOT NULL DEFAULT 'active' CHECK (status IN ('active','suspended','archived'))` | Lifecycle |
| `created_at` | `timestamptz` | `NOT NULL DEFAULT now()` | UTC |

### 3. `roles`, `permissions`, `role_permissions`
- `roles`: `id uuid PK`, `name text NOT NULL UNIQUE` (`org_admin`, `clinician`, `pharmacist`, `reviewer`, `patient`, `auditor`), `description text`, `created_at timestamptz`.
- `permissions`: `id uuid PK`, `code text NOT NULL UNIQUE` (e.g. `patients:read`, `patients:write`, `assessments:run`, `alerts:review`, `audit:read`), `description text`.
- `role_permissions`: `role_id uuid FK → roles(id) ON DELETE CASCADE`, `permission_id uuid FK → permissions(id) ON DELETE CASCADE`, `PRIMARY KEY (role_id, permission_id)`.

### 4. `organization_memberships`
| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `uuid` | `PRIMARY KEY DEFAULT gen_random_uuid()` | |
| `organization_id` | `uuid` | `NOT NULL FK → organizations(id) ON DELETE RESTRICT` | |
| `user_id` | `uuid` | `NOT NULL FK → profiles(id) ON DELETE RESTRICT` | |
| `role_id` | `uuid` | `NOT NULL FK → roles(id) ON DELETE RESTRICT` | |
| `status` | `text` | `NOT NULL DEFAULT 'active' CHECK (status IN ('invited','active','suspended','revoked'))` | |
| `created_at` | `timestamptz` | `NOT NULL DEFAULT now()` | |
| **Unique** | | `UNIQUE (organization_id, user_id)` | One membership per user per org |

### 5. `patient_access`
Organization membership alone does **not** grant access to every patient; access is granted and revoked explicitly.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `uuid` | `PRIMARY KEY DEFAULT gen_random_uuid()` | |
| `organization_id` | `uuid` | `NOT NULL FK → organizations(id) ON DELETE RESTRICT` | Tenant scope |
| `patient_id` | `uuid` | `NOT NULL FK → patients(id) ON DELETE RESTRICT` | Target patient |
| `user_id` | `uuid` | `NOT NULL FK → profiles(id) ON DELETE RESTRICT` | Assigned clinician/user |
| `access_level` | `text` | `NOT NULL CHECK (access_level IN ('read','write','care_lead'))` | Granularity |
| `granted_by` | `uuid` | `NULL FK → profiles(id) ON DELETE SET NULL` | |
| `granted_at` | `timestamptz` | `NOT NULL DEFAULT now()` | |
| `revoked_at` | `timestamptz` | `NULL` | Soft revocation preserves history |
| **Index** | | `INDEX (organization_id, user_id, patient_id) WHERE revoked_at IS NULL` | Fast active check |

---

## 2.2.4 — Patient & Clinical Data Dictionary

### 1. `patients` (additive evolution of existing table)
Existing columns (`id`, `age`, `weight_kg`, `egfr`, `pregnant`, `diagnoses_json`, `created_at`) are preserved during the initial Alembic migration so the existing engine and API never break.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `uuid` | `PRIMARY KEY DEFAULT gen_random_uuid()` | Migrated from `varchar(36)` |
| `organization_id` | `uuid` | `NULL` initially → `NOT NULL FK → organizations(id) ON DELETE RESTRICT` after backfill | Tenant owner |
| `created_by` | `uuid` | `NULL FK → profiles(id) ON DELETE SET NULL` | Actor |
| `age` | `integer` | `NULL CHECK (age IS NULL OR (age >= 0 AND age <= 130))` | Existing |
| `weight_kg` | `double precision` | `NULL CHECK (weight_kg IS NULL OR weight_kg > 0)` | Existing |
| `egfr` | `double precision` | `NULL CHECK (egfr IS NULL OR egfr >= 0)` | Existing |
| `pregnant` | `boolean` | `NOT NULL DEFAULT false` | Existing |
| `diagnoses_json` | `jsonb` | `NOT NULL DEFAULT '[]'::jsonb` | Existing compatibility |
| `allergy_status` | `text` | `NOT NULL DEFAULT 'unknown' CHECK (allergy_status IN ('unknown','none_known','documented'))` | Unknown ≠ absent |
| `archived_at` | `timestamptz` | `NULL` | Soft archive instead of hard delete |
| `created_at` | `timestamptz` | `NOT NULL DEFAULT now()` | UTC |
| `updated_at` | `timestamptz` | `NOT NULL DEFAULT now()` | UTC |

### 2. `patient_identifiers`
- `id uuid PK`, `organization_id uuid NOT NULL FK`, `patient_id uuid NOT NULL FK → patients(id) ON DELETE RESTRICT`, `system text NOT NULL` (e.g. `hospital_mrn`, `abha`), `value text NOT NULL`, `created_at timestamptz NOT NULL DEFAULT now()`.
- **Unique**: `UNIQUE (organization_id, system, value)`.

### 3. `patient_conditions` (longitudinal diagnoses)
- `id uuid PK`, `organization_id uuid NOT NULL FK`, `patient_id uuid NOT NULL FK`, `condition_name text NOT NULL`, `code_system text NULL`, `code text NULL`, `clinical_status text NOT NULL CHECK (clinical_status IN ('active','resolved','inactive','unknown'))`, `verification_status text NOT NULL DEFAULT 'unconfirmed'`, `source text NOT NULL`, `recorded_by uuid NULL FK → profiles(id)`, `onset_at timestamptz NULL`, `recorded_at timestamptz NOT NULL DEFAULT now()`.

### 4. `patient_allergies` (unknown ≠ absent)
- `id uuid PK`, `organization_id uuid NOT NULL FK`, `patient_id uuid NOT NULL FK`, `substance text NOT NULL`, `reaction text NULL`, `severity text NOT NULL DEFAULT 'unknown' CHECK (severity IN ('mild','moderate','severe','unknown'))`, `clinical_status text NOT NULL DEFAULT 'active'`, `verification_status text NOT NULL DEFAULT 'unconfirmed'`, `source text NOT NULL`, `recorded_by uuid NULL FK → profiles(id)`, `recorded_at timestamptz NOT NULL DEFAULT now()`.

### 5. `clinical_observations` (eGFR, weight, BP, labs with units)
- `id uuid PK`, `organization_id uuid NOT NULL FK`, `patient_id uuid NOT NULL FK`, `observation_type text NOT NULL` (e.g. `egfr`, `weight`, `bp_systolic`), `value_numeric double precision NULL`, `value_text text NULL`, `unit text NULL`, `observed_at timestamptz NOT NULL`, `recorded_at timestamptz NOT NULL DEFAULT now()`, `source text NOT NULL`, `recorded_by uuid NULL FK → profiles(id)`.
- **Index**: `INDEX (patient_id, observation_type, observed_at DESC)`.

### 6. `patient_encounters`, `patient_care_teams`, `patient_consents`
- `patient_encounters`: `id uuid PK`, `organization_id uuid NOT NULL FK`, `patient_id uuid NOT NULL FK`, `encounter_type text NOT NULL`, `started_at timestamptz NOT NULL`, `ended_at timestamptz NULL`, `clinician_id uuid NULL FK → profiles(id)`.
- `patient_care_teams`: `id uuid PK`, `organization_id uuid NOT NULL FK`, `patient_id uuid NOT NULL FK`, `user_id uuid NOT NULL FK → profiles(id)`, `role_label text NOT NULL`, `active boolean NOT NULL DEFAULT true`, `assigned_at timestamptz NOT NULL DEFAULT now()`.
- `patient_consents`: `id uuid PK`, `organization_id uuid NOT NULL FK`, `patient_id uuid NOT NULL FK`, `scope text NOT NULL`, `status text NOT NULL CHECK (status IN ('granted','withdrawn','expired'))`, `recorded_at timestamptz NOT NULL DEFAULT now()`, `expires_at timestamptz NULL`.

---

## Cross-Table Security & Isolation Rules
1. **Authentication ≠ Authorization ≠ Clinical Ownership**: Supabase Auth proves *who* is calling; `organization_memberships` + `role_permissions` + `patient_access` prove *what* they can access; `organization_id` + `patient_id` prove *ownership*.
2. **No Hard Deletes on Clinical Records**: `ON DELETE RESTRICT` on `patients` and clinical history tables; use `archived_at` / `revoked_at` to preserve clinical traceability.
3. **Pure Engine Boundary**: `backend/app/engine/` continues to consume Pydantic domain models only — zero SQLAlchemy or Supabase dependencies.
