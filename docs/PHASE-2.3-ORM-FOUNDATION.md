# MediSentry — Phase 2.3.1–2.3.4 ORM Foundation

**Status:** Implemented in source; local SQLite ORM smoke tests passed. Full project regression remains pending because the inspection runtime does not have the project's `jellyfish` dependency installed.

## Scope

This implementation establishes:
- One shared SQLAlchemy 2.x declarative base and metadata registry.
- Reusable UUID and timestamp conventions.
- Identity, organization, membership, role, permission and patient-access models.
- Patient identity and longitudinal clinical-record models.
- Backward-compatible imports through `app.db.models`.
- Existing patient-medication, assessment and alert ORM classes retained.

## Package layout

```text
backend/app/db/
├── base.py                 # one DeclarativeBase
├── mixins.py               # GUID, UUID and timestamp conventions
├── models/
│   └── __init__.py         # model registry / public imports
└── session.py              # existing session factory (not redesigned in this batch)
```

The `app.db.models` import path remains valid, so existing services and tests do not need an import rewrite.

## UUID convention

`GUID` is a SQLAlchemy `TypeDecorator`:
- PostgreSQL: native `UUID`.
- SQLite: string storage compatible with canonical 36-character UUIDs.
- Python: UUID values are represented as canonical strings.

This is intentional: the existing local SQLite database may contain hyphenated UUID strings. Using SQLAlchemy's generic `Uuid` directly can change SQLite's physical representation and make existing local records harder to query during the transition.

The Phase 2.4 migration must inspect the actual Supabase PostgreSQL schema and data before converting any legacy string UUID columns to native UUID. Do not run a destructive reset.

## Timestamp convention

- `created_at` and `updated_at` are timezone-aware SQLAlchemy columns.
- Database defaults use `now()`.
- `updated_at` uses SQLAlchemy `onupdate`.
- History-oriented records use `CreatedAtMixin` and should be treated as append-only by application services.

SQLite does not fully emulate PostgreSQL timezone behavior; timezone semantics must be verified against PostgreSQL in Phase 2.4 integration tests.

## Identity and Supabase Auth

`profiles.id` is designed to equal the UUID from Supabase `auth.users.id`. The Supabase `auth` schema is managed by Supabase and is not recreated by this ORM package. A production Alembic migration should add and verify the cross-schema FK against `auth.users(id)` after checking project permissions and migration behavior.

The ORM does not store passwords or authentication secrets.

## Tenant and patient access

- Organizations are the tenant boundary.
- A user can have memberships in multiple organizations.
- Membership roles are many-to-many, allowing multiple roles per membership.
- Patient access is represented separately from organization membership.
- `patients.organization_id` is nullable during staged migration/backfill of legacy records. It must become mandatory for new tenant-owned records and later be enforced by a reviewed migration.
- API authorization and PostgreSQL RLS remain mandatory. ORM relationships are not an authorization system.

Before enabling RLS, Phase 2.6–2.8 must enforce active membership, patient assignment, role permissions and cross-tenant denial. Composite tenant-consistency constraints should be finalized alongside the approved Phase 2.2 ERD and migration plan.

## Patient clinical records

The initial patient domain includes:
- Patient identifiers scoped to an organization.
- Longitudinal conditions.
- Allergy records and an explicit patient-level allergy knowledge state (`unknown`, `no_known_allergies`, `known_allergies`).
- Clinical observations with effective time, value and unit.
- Encounters.
- Care-team memberships.
- Consent records.

A missing allergy row does not mean no known allergies. The patient-level allergy state preserves that distinction.

Clinical observations allow numeric or textual values. No generic non-negative constraint is imposed on numeric observations because valid clinical measurements can be negative depending on the measurement and unit. Domain-specific validation belongs with the observation code/system and clinical input validation.

## Backward compatibility

The existing `PatientRow`, `PatientMedicationRow`, `AssessmentRow` and `AlertRow` class names remain available. The existing patient fields used by the assessment pipeline (`age`, `weight_kg`, `egfr`, `pregnant`, `diagnoses_json`) are retained while the normalized clinical tables are introduced.

Relationship cascades deliberately avoid automatically deleting clinical history, assessments, alerts or review history when a patient is deleted. Deletion and retention are controlled workflows, not ORM convenience cascades.

## Important migration boundary

This phase defines ORM metadata. It does **not**:
- Create or apply Alembic migrations.
- Alter the live Supabase database.
- Add the Supabase `auth.users` FK.
- Enable RLS or authorize API requests.
- Backfill legacy patients into an organization.
- Change the FastAPI startup lifecycle away from `create_all()` yet.

Those are handled in the following database/security phases after the migration plan is reviewed. Do not treat `Base.metadata.create_all()` as a production migration mechanism.
