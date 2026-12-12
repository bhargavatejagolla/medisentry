from __future__ import annotations

import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text

ADMIN_URL = os.getenv("RLS_TEST_ADMIN_DATABASE_URL")
APP_URL = os.getenv("RLS_TEST_APP_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not (ADMIN_URL and APP_URL),
    reason="Set RLS_TEST_ADMIN_DATABASE_URL and RLS_TEST_APP_DATABASE_URL for live PostgreSQL RLS tests.",
)


def test_authenticated_patient_rls_and_negative_access() -> None:
    admin_engine = create_engine(ADMIN_URL, pool_pre_ping=True)
    app_engine = create_engine(APP_URL, pool_pre_ping=True)
    user_id, org_id, patient_id = str(uuid4()), str(uuid4()), str(uuid4())
    other_org_id, other_patient_id = str(uuid4()), str(uuid4())

    try:
        with admin_engine.begin() as admin:
            admin.execute(text("""
                INSERT INTO profiles (id, is_active) VALUES (CAST(:id AS uuid), true)
            """), {"id": user_id})
            admin.execute(text("""
                INSERT INTO organizations (id, name, slug, organization_type, status, timezone)
                VALUES (CAST(:id AS uuid), 'RLS Test Clinic', :slug, 'clinic', 'active', 'UTC')
            """), {"id": org_id, "slug": f"rls-{org_id[:8]}"})
            admin.execute(text("""
                INSERT INTO organizations (id, name, slug, organization_type, status, timezone)
                VALUES (CAST(:id AS uuid), 'Other Test Clinic', :slug, 'clinic', 'active', 'UTC')
            """), {"id": other_org_id, "slug": f"other-{other_org_id[:8]}"})
            admin.execute(text("""
                INSERT INTO organization_memberships (id, organization_id, user_id, status)
                VALUES (CAST(:id AS uuid), CAST(:org AS uuid), CAST(:user AS uuid), 'active')
            """), {"id": str(uuid4()), "org": org_id, "user": user_id})
            for pid, oid in ((patient_id, org_id), (other_patient_id, other_org_id)):
                admin.execute(text("""
                    INSERT INTO patients (id, organization_id, age, pregnant, diagnoses_json, status, allergy_status)
                    VALUES (CAST(:id AS uuid), CAST(:org AS uuid), 55, false, '[]', 'active', 'unknown')
                """), {"id": pid, "org": oid})

        with app_engine.connect() as app:
            with app.begin():
                role = app.execute(text("""
                    SELECT r.rolsuper, r.rolbypassrls,
                           pg_get_userbyid(c.relowner) = current_user AS owns_patient_table
                    FROM pg_roles r CROSS JOIN pg_class c
                    WHERE r.rolname = current_user AND c.oid = 'public.patients'::regclass
                """)).one()
                assert role.rolsuper is False
                assert role.rolbypassrls is False
                assert role.owns_patient_table is False
                # Anonymous database context sees no PHI.
                assert app.execute(text("SELECT id FROM public.patients WHERE id = CAST(:id AS uuid)"),
                                   {"id": patient_id}).first() is None
                app.execute(text("SELECT set_config('app.user_id', :u, true), set_config('app.organization_id', :o, true), set_config('app.permission', 'patient.read', true)"),
                            {"u": user_id, "o": org_id})
                # Organization membership alone is not patient authorization.
                assert app.execute(text("SELECT id FROM public.patients WHERE id = CAST(:id AS uuid)"),
                                   {"id": patient_id}).first() is None
                # Cross-organization record remains invisible.
                assert app.execute(text("SELECT id FROM public.patients WHERE id = CAST(:id AS uuid)"),
                                   {"id": other_patient_id}).first() is None

            # Grant is committed by the administrator, then checked in a fresh
            # app transaction to avoid transaction-snapshot ambiguity.
            with admin_engine.begin() as admin:
                admin.execute(text("""
                    INSERT INTO patient_access (id, patient_id, user_id, granted_by, access_level, status, starts_at)
                    VALUES (CAST(:id AS uuid), CAST(:patient AS uuid), CAST(:user AS uuid),
                            CAST(:user AS uuid), 'read', 'active', now())
                """), {"id": str(uuid4()), "patient": patient_id, "user": user_id})

            with app.begin():
                app.execute(text("SELECT set_config('app.user_id', :u, true), set_config('app.organization_id', :o, true), set_config('app.permission', 'patient.read', true)"),
                            {"u": user_id, "o": org_id})
                assert app.execute(text("SELECT id FROM public.patients WHERE id = CAST(:id AS uuid)"),
                                   {"id": patient_id}).first() is not None
                # A read-only grant cannot update the patient.
                result = app.execute(text("UPDATE public.patients SET age = 56 WHERE id = CAST(:id AS uuid)"),
                                     {"id": patient_id})
                assert result.rowcount == 0
    finally:
        with admin_engine.begin() as admin:
            admin.execute(text("DELETE FROM patient_access WHERE patient_id IN (CAST(:p AS uuid), CAST(:op AS uuid))"),
                          {"p": patient_id, "op": other_patient_id})
            admin.execute(text("DELETE FROM patients WHERE id IN (CAST(:p AS uuid), CAST(:op AS uuid))"),
                          {"p": patient_id, "op": other_patient_id})
            admin.execute(text("DELETE FROM organization_memberships WHERE user_id = CAST(:u AS uuid)"),
                          {"u": user_id})
            admin.execute(text("DELETE FROM profiles WHERE id = CAST(:u AS uuid)"), {"u": user_id})
            admin.execute(text("DELETE FROM organizations WHERE id IN (CAST(:o AS uuid), CAST(:oo AS uuid))"),
                          {"o": org_id, "oo": other_org_id})
        app_engine.dispose()
        admin_engine.dispose()
