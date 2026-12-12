# MediSentry — Phase 2.3.1–2.3.4 ORM Foundation

## Package Layout
```text
backend/app/db/
├── base.py                 # Single shared DeclarativeBase
├── mixins.py               # GUID (PG UUID / SQLite CHAR(36)), CreatedAtMixin, TimestampMixin
├── models/
│   ├── __init__.py         # Backwards-compatible public exports (app.db.models)
│   ├── identity.py         # profiles, organizations, roles, permissions, memberships, patient_access
│   ├── patient.py          # patients, identifiers, conditions, allergies, observations, encounters, care_teams, consents
│   └── clinical.py         # patient_medications, assessments, alerts (retained for 2.3.5-2.3.6 expansion)
└── session.py              # Engine + SessionLocal + pool_pre_ping
```

## Key Decisions
- `GUID` compiles to native `UUID` on PostgreSQL and `CHAR(36)` on SQLite so local SQLite data stays compatible.
- `app.db.models` import path is preserved for all existing services and tests.
- `ON DELETE RESTRICT` replaces `CASCADE` on clinical history to prevent accidental deletion of longitudinal records.
- `patients.organization_id` is nullable during staged migration/backfill.
- `backend/app/engine/` remains 100% independent of SQLAlchemy and Supabase.
