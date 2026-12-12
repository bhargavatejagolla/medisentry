"""Patient-level authorization and PostgreSQL row-level security.

Revision ID: 0004_patient_access_rls
Revises: 0003_rbac_catalogue
"""
from __future__ import annotations

from alembic import op

revision = "0004_patient_access_rls"
down_revision = "0003_rbac_catalogue"
branch_labels = None
depends_on = None

PATIENT_TABLES = (
    "patient_identifiers", "patient_conditions", "patient_allergies",
    "clinical_observations", "patient_encounters", "patient_consents",
    "patient_medications", "medication_sources", "medication_reconciliation_sessions",
    "medication_orders", "medication_administrations", "patient_access",
    "patient_care_teams",
)
ASSESSMENT_TABLES = ("alerts", "assessment_medication_snapshots", "clinical_evidence")
CATALOGUE_TABLES = (
    "medication_catalogue_versions",
    "medication_ingredients", "medication_concepts",
    "medication_concept_ingredients", "medication_products",
)


def upgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        # SQLite is used for fast unit tests; PostgreSQL RLS is verified in a
        # dedicated Supabase/PostgreSQL integration environment.
        return
    op.execute("""
    CREATE OR REPLACE FUNCTION public.medisentry_current_user_id()
    RETURNS text LANGUAGE sql STABLE
    SET search_path = pg_catalog, public
    AS $$ SELECT nullif(current_setting('app.user_id', true), '') $$;
    """)
    op.execute("""
    CREATE OR REPLACE FUNCTION public.medisentry_current_organization_id()
    RETURNS text LANGUAGE sql STABLE
    SET search_path = pg_catalog, public
    AS $$ SELECT nullif(current_setting('app.organization_id', true), '') $$;
    """)
    # SECURITY DEFINER functions are narrowly scoped, use a fixed search_path,
    # accept only scalar IDs, and expose only a boolean authorization decision.
    op.execute("""
    CREATE OR REPLACE FUNCTION public.medisentry_can_access_patient(p_patient_id text, p_level text DEFAULT 'read')
    RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER
    SET search_path = pg_catalog, public
    SET row_security = off
    AS $$
      SELECT EXISTS (
        SELECT 1 FROM public.patients p
        JOIN public.organization_memberships m
          ON m.organization_id = p.organization_id
         AND m.user_id::text = public.medisentry_current_user_id()
         AND m.status = 'active'
        JOIN public.organizations o
          ON o.id = p.organization_id AND o.status = 'active'
        WHERE p.id::text = p_patient_id
          AND p.organization_id::text = public.medisentry_current_organization_id()
          AND (
            EXISTS (
              SELECT 1 FROM public.patient_access pa
              WHERE pa.organization_id = p.organization_id
                AND pa.patient_id = p.id
                AND pa.user_id::text = public.medisentry_current_user_id()
                AND pa.revoked_at IS NULL
                AND CASE p_level
                  WHEN 'read' THEN pa.access_level IN ('read','write','care_lead')
                  WHEN 'write' THEN pa.access_level IN ('write','care_lead')
                  WHEN 'manage' THEN pa.access_level = 'care_lead'
                  WHEN 'care_lead' THEN pa.access_level = 'care_lead'
                  ELSE false END
            ) OR (
              p_level IN ('read','write') AND EXISTS (
                SELECT 1 FROM public.patient_care_teams ct
                WHERE ct.organization_id = p.organization_id
                  AND ct.patient_id = p.id
                  AND ct.user_id::text = public.medisentry_current_user_id()
                  AND ct.active = true
                  AND (p_level = 'read' OR ct.role_label IN
                    ('clinician','attending_clinician','pharmacist','care_manager'))
              )
            )
          )
      )
    $$;
    """)
    op.execute("""
    CREATE OR REPLACE FUNCTION public.medisentry_can_access_assessment(p_assessment_id text, p_level text DEFAULT 'read')
    RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER
    SET search_path = pg_catalog, public SET row_security = off
    AS $$ SELECT EXISTS (
      SELECT 1 FROM public.assessments a
      WHERE a.id::text = p_assessment_id
        AND public.medisentry_can_access_patient(a.patient_id::text, p_level)
    ) $$;
    """)
    op.execute("""
    CREATE OR REPLACE FUNCTION public.medisentry_can_access_alert(p_alert_id text, p_level text DEFAULT 'read')
    RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER
    SET search_path = pg_catalog, public SET row_security = off
    AS $$ SELECT EXISTS (
      SELECT 1 FROM public.alerts al
      WHERE al.id::text = p_alert_id
        AND public.medisentry_can_access_assessment(al.assessment_id::text, p_level)
    ) $$;
    """)

    rls_tables = (
        "profiles", "organizations", "organization_memberships",
        "roles", "permissions", "role_permissions", "patients", *PATIENT_TABLES,
        "assessments", *ASSESSMENT_TABLES, "medication_reconciliation_items",
        "medication_changes", "alert_reviews", "audit_events", *CATALOGUE_TABLES,
    )
    for table in rls_tables:
        op.execute(f'ALTER TABLE public."{table}" ENABLE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE public."{table}" FORCE ROW LEVEL SECURITY')

    op.execute("""CREATE POLICY profiles_self_select ON public.profiles
      FOR SELECT USING (id::text = public.medisentry_current_user_id())""")
    op.execute("""CREATE POLICY profiles_self_insert ON public.profiles
      FOR INSERT WITH CHECK (id::text = public.medisentry_current_user_id())""")
    op.execute("""CREATE POLICY profiles_self_update ON public.profiles
      FOR UPDATE USING (id::text = public.medisentry_current_user_id())
      WITH CHECK (id::text = public.medisentry_current_user_id())""")
    op.execute("""CREATE POLICY organizations_member_select ON public.organizations
      FOR SELECT USING (EXISTS (SELECT 1 FROM public.organization_memberships m
          WHERE m.organization_id = organizations.id
            AND m.user_id::text = public.medisentry_current_user_id()
            AND m.status = 'active'))""")
    op.execute("""CREATE POLICY memberships_self_or_org_select ON public.organization_memberships
      FOR SELECT USING (user_id::text = public.medisentry_current_user_id()
        OR (organization_id::text = public.medisentry_current_organization_id()
          AND current_setting('app.permission', true) IN ('membership.read','membership.manage','membership.role.assign','patient.update')))""")
    op.execute("""CREATE POLICY memberships_role_assign_update ON public.organization_memberships
      FOR UPDATE USING (
        organization_id::text = public.medisentry_current_organization_id()
        AND current_setting('app.permission', true) = 'membership.role.assign'
      )
      WITH CHECK (
        organization_id::text = public.medisentry_current_organization_id()
        AND current_setting('app.permission', true) = 'membership.role.assign'
        AND EXISTS (SELECT 1 FROM public.roles r
          WHERE r.id = organization_memberships.role_id
            AND r.name IN ('clinician','reviewer'))
      )""")
    op.execute("""CREATE POLICY roles_authenticated_select ON public.roles
      FOR SELECT USING (public.medisentry_current_user_id() IS NOT NULL)""")
    op.execute("""CREATE POLICY permissions_authenticated_select ON public.permissions
      FOR SELECT USING (public.medisentry_current_user_id() IS NOT NULL)""")
    op.execute("""CREATE POLICY role_permissions_authenticated_select ON public.role_permissions
      FOR SELECT USING (public.medisentry_current_user_id() IS NOT NULL)""")

    op.execute("""CREATE POLICY patients_select_authorized ON public.patients
      FOR SELECT USING (public.medisentry_can_access_patient(id::text, 'read'))""")
    op.execute("""CREATE POLICY patients_insert_in_org ON public.patients
      FOR INSERT WITH CHECK (organization_id::text = public.medisentry_current_organization_id()
        AND current_setting('app.permission', true) = 'patient.create')""")
    op.execute("""CREATE POLICY patients_update_authorized ON public.patients
      FOR UPDATE USING (public.medisentry_can_access_patient(id::text, 'write'))
      WITH CHECK (public.medisentry_can_access_patient(id::text, 'write'))""")

    for table in PATIENT_TABLES:
        if table == "patient_access":
            op.execute("""CREATE POLICY patient_access_select ON public.patient_access
              FOR SELECT USING (public.medisentry_can_access_patient(patient_id::text, 'manage')
                OR user_id::text = public.medisentry_current_user_id())""")
            op.execute("""CREATE POLICY patient_access_insert ON public.patient_access
              FOR INSERT WITH CHECK (
                organization_id::text = public.medisentry_current_organization_id()
                AND granted_by::text = public.medisentry_current_user_id()
                AND (
                  public.medisentry_can_access_patient(patient_id::text, 'manage')
                  OR (current_setting('app.permission', true) = 'patient.create'
                    AND user_id::text = public.medisentry_current_user_id())
                ))""")
            op.execute("""CREATE POLICY patient_access_update ON public.patient_access
              FOR UPDATE USING (public.medisentry_can_access_patient(patient_id::text, 'manage'))
              WITH CHECK (public.medisentry_can_access_patient(patient_id::text, 'manage'))""")
        elif table == "patient_care_teams":
            op.execute("""CREATE POLICY patient_care_team_select ON public.patient_care_teams
              FOR SELECT USING (public.medisentry_can_access_patient(patient_id::text, 'read')
                OR user_id::text = public.medisentry_current_user_id())""")
            op.execute("""CREATE POLICY patient_care_team_insert ON public.patient_care_teams
              FOR INSERT WITH CHECK (
                organization_id::text = public.medisentry_current_organization_id()
                AND (
                  public.medisentry_can_access_patient(patient_id::text, 'manage')
                  OR (current_setting('app.permission', true) = 'patient.create'
                    AND user_id::text = public.medisentry_current_user_id())
                ))""")
            op.execute("""CREATE POLICY patient_care_team_update ON public.patient_care_teams
              FOR UPDATE USING (public.medisentry_can_access_patient(patient_id::text, 'manage'))
              WITH CHECK (public.medisentry_can_access_patient(patient_id::text, 'manage'))""")
        else:
            op.execute(f'''CREATE POLICY {table}_patient_select ON public."{table}"
              FOR SELECT USING (public.medisentry_can_access_patient(patient_id::text, 'read'))''')
            op.execute(f'''CREATE POLICY {table}_patient_insert ON public."{table}"
              FOR INSERT WITH CHECK (public.medisentry_can_access_patient(patient_id::text, 'write'))''')
            op.execute(f'''CREATE POLICY {table}_patient_update ON public."{table}"
              FOR UPDATE USING (public.medisentry_can_access_patient(patient_id::text, 'write'))
              WITH CHECK (public.medisentry_can_access_patient(patient_id::text, 'write'))''')

    op.execute("""CREATE POLICY assessments_patient_select ON public.assessments
      FOR SELECT USING (public.medisentry_can_access_patient(patient_id::text, 'read'))""")
    op.execute("""CREATE POLICY assessments_patient_insert ON public.assessments
      FOR INSERT WITH CHECK (public.medisentry_can_access_patient(patient_id::text, 'write'))""")

    for table in ASSESSMENT_TABLES:
        op.execute(f'''CREATE POLICY {table}_assessment_select ON public."{table}"
          FOR SELECT USING (public.medisentry_can_access_assessment(assessment_id::text, 'read'))''')
        op.execute(f'''CREATE POLICY {table}_assessment_insert ON public."{table}"
          FOR INSERT WITH CHECK (public.medisentry_can_access_assessment(assessment_id::text, 'write'))''')
        if table == "alerts":
            op.execute('''CREATE POLICY alerts_review_update ON public.alerts
              FOR UPDATE USING (public.medisentry_can_access_assessment(assessment_id::text, 'read')
                AND current_setting('app.permission', true) = 'alert.review')
              WITH CHECK (public.medisentry_can_access_assessment(assessment_id::text, 'read')
                AND current_setting('app.permission', true) = 'alert.review')''')

    op.execute("""CREATE POLICY reconciliation_items_select ON public.medication_reconciliation_items
      FOR SELECT USING (EXISTS (SELECT 1 FROM public.medication_reconciliation_sessions s
        WHERE s.id = medication_reconciliation_items.session_id
          AND public.medisentry_can_access_patient(s.patient_id::text, 'read')))""")
    op.execute("""CREATE POLICY reconciliation_items_insert ON public.medication_reconciliation_items
      FOR INSERT WITH CHECK (EXISTS (SELECT 1 FROM public.medication_reconciliation_sessions s
        WHERE s.id = medication_reconciliation_items.session_id
          AND public.medisentry_can_access_patient(s.patient_id::text, 'write')))""")
    op.execute("""CREATE POLICY reconciliation_items_update ON public.medication_reconciliation_items
      FOR UPDATE USING (EXISTS (SELECT 1 FROM public.medication_reconciliation_sessions s
        WHERE s.id = medication_reconciliation_items.session_id
          AND public.medisentry_can_access_patient(s.patient_id::text, 'write')))
      WITH CHECK (EXISTS (SELECT 1 FROM public.medication_reconciliation_sessions s
        WHERE s.id = medication_reconciliation_items.session_id
          AND public.medisentry_can_access_patient(s.patient_id::text, 'write')))""")
    op.execute("""CREATE POLICY medication_changes_select ON public.medication_changes
      FOR SELECT USING (EXISTS (SELECT 1 FROM public.patient_medications pm
        WHERE pm.id = medication_changes.patient_medication_id
          AND public.medisentry_can_access_patient(pm.patient_id::text, 'read')))""")
    op.execute("""CREATE POLICY medication_changes_insert ON public.medication_changes
      FOR INSERT WITH CHECK (EXISTS (SELECT 1 FROM public.patient_medications pm
        WHERE pm.id = medication_changes.patient_medication_id
          AND public.medisentry_can_access_patient(pm.patient_id::text, 'write')))""")
    op.execute("""CREATE POLICY alert_reviews_select ON public.alert_reviews
      FOR SELECT USING (public.medisentry_can_access_alert(alert_id::text, 'read'))""")
    op.execute("""CREATE POLICY alert_reviews_insert ON public.alert_reviews
      FOR INSERT WITH CHECK (public.medisentry_can_access_alert(alert_id::text, 'read')
        AND (reviewer_id IS NULL OR reviewer_id::text = public.medisentry_current_user_id()))""")
    op.execute("""CREATE POLICY audit_events_select ON public.audit_events
      FOR SELECT USING (organization_id::text = public.medisentry_current_organization_id()
        AND current_setting('app.permission', true) = 'audit.read'
        AND (patient_id IS NULL OR public.medisentry_can_access_patient(patient_id::text, 'read')))""")
    op.execute("""CREATE POLICY audit_events_insert ON public.audit_events
      FOR INSERT WITH CHECK (organization_id::text = public.medisentry_current_organization_id()
        AND actor_user_id::text = public.medisentry_current_user_id()
        AND (patient_id IS NULL OR public.medisentry_can_access_patient(
          patient_id::text, CASE WHEN current_setting('app.permission', true) = 'alert.review' THEN 'read' ELSE 'write' END)))""")

    # Reference catalogue is non-PHI and read-only to application identities.
    for table in CATALOGUE_TABLES:
        op.execute(f'''CREATE POLICY {table}_read_catalogue ON public."{table}"
          FOR SELECT USING (public.medisentry_current_user_id() IS NOT NULL)''')


def downgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    # This downgrade removes database-enforced authorization. Use only in a
    # disposable development database after taking a backup.
    tables = (
        "profiles", "organizations", "organization_memberships",
        "roles", "permissions", "role_permissions", "patients", *PATIENT_TABLES,
        "assessments", *ASSESSMENT_TABLES, "medication_reconciliation_items",
        "medication_changes", "alert_reviews", "audit_events", *CATALOGUE_TABLES,
    )
    for table in tables:
        op.execute(f'ALTER TABLE public."{table}" DISABLE ROW LEVEL SECURITY')
    for function in (
        "medisentry_can_access_alert(text,text)",
        "medisentry_can_access_assessment(text,text)",
        "medisentry_can_access_patient(text,text)",
        "medisentry_current_organization_id()",
        "medisentry_current_user_id()",
    ):
        op.execute(f"DROP FUNCTION IF EXISTS public.{function} CASCADE")
