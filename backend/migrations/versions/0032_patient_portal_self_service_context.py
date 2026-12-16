"""Allow verified patients to read their own records and submit unverified context.

Revision ID: 0032_patient_portal_context
Revises: 0031_phase10_10_access_notifs
"""
from __future__ import annotations

from alembic import op

revision = "0032_patient_portal_context"
down_revision = "0031_phase10_10_access_notifs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return

    # SECURITY DEFINER avoids recursive RLS evaluation on patient_user_links.
    # It only answers whether the current authenticated subject has a live,
    # verified link to this exact patient (and optionally organization).
    op.execute("""
    CREATE OR REPLACE FUNCTION public.medisentry_patient_user_link_can_access_patient(
      p_patient_id text, p_organization_id text DEFAULT NULL
    ) RETURNS boolean
    LANGUAGE sql STABLE SECURITY DEFINER
    SET search_path = pg_catalog, public
    SET row_security = off
    AS $$
      SELECT EXISTS (
        SELECT 1 FROM public.patient_user_links l
        JOIN public.patients p ON p.id = l.patient_id
        JOIN public.organizations o ON o.id = l.organization_id
        WHERE l.patient_id::text = p_patient_id
          AND l.user_id::text = public.medisentry_current_user_id()
          AND l.verification_status = 'verified'
          AND l.revoked_at IS NULL
          AND p.archived_at IS NULL
          AND p.organization_id = l.organization_id
          AND o.status = 'active'
          AND (p_organization_id IS NULL OR l.organization_id::text = p_organization_id)
      )
    $$;
    """)

    # Onboarding needs a minimal, non-PHI organization directory before the
    # patient has an organization membership.
    op.execute("""
      CREATE POLICY organizations_patient_onboarding_select
      ON public.organizations FOR SELECT
      USING (status = 'active' AND public.medisentry_current_user_id() IS NOT NULL)
    """)

    # Patient identity and their own linked record can be read by the patient.
    op.execute("""
      CREATE POLICY patients_verified_link_self_select
      ON public.patients FOR SELECT
      USING (public.medisentry_patient_user_link_can_access_patient(id::text))
    """)

    # Explicit self-read policies for the portal's persisted record views.
    op.execute('''CREATE POLICY patient_medications_verified_patient_self_select
      ON public."patient_medications" FOR SELECT
      USING (public.medisentry_patient_user_link_can_access_patient(patient_id::text))''')
    for table in ("patient_documents", "patient_conditions", "patient_allergies", "clinical_observations"):
        op.execute(f'''CREATE POLICY {table}_verified_patient_self_select
          ON public."{table}" FOR SELECT
          USING (public.medisentry_patient_user_link_can_access_patient(patient_id::text, organization_id::text))''')

    # Patient prescription uploads are still validated by FastAPI and written
    # with the server-side storage credential. This policy only permits the
    # linked patient to create the corresponding metadata row.
    op.execute("""
      CREATE POLICY patient_documents_verified_patient_self_insert
      ON public.patient_documents FOR INSERT
      WITH CHECK (
        uploaded_by::text = public.medisentry_current_user_id()
        AND status = 'active'
        AND public.medisentry_patient_user_link_can_access_patient(patient_id::text, organization_id::text)
      )
    """)

    # A patient may submit only unverified, patient-reported context. They may
    # not update, verify, refute, or delete clinician-entered clinical records.
    op.execute("""
      CREATE POLICY patient_conditions_patient_reported_insert
      ON public.patient_conditions FOR INSERT
      WITH CHECK (
        source = 'patient_reported'
        AND verification_status = 'unconfirmed'
        AND recorded_by::text = public.medisentry_current_user_id()
        AND public.medisentry_patient_user_link_can_access_patient(patient_id::text, organization_id::text)
      )
    """)
    op.execute("""
      CREATE POLICY patient_allergies_patient_reported_insert
      ON public.patient_allergies FOR INSERT
      WITH CHECK (
        source = 'patient_reported'
        AND verification_status = 'unconfirmed'
        AND recorded_by::text = public.medisentry_current_user_id()
        AND public.medisentry_patient_user_link_can_access_patient(patient_id::text, organization_id::text)
      )
    """)
    op.execute("""
      CREATE POLICY clinical_observations_patient_reported_insert
      ON public.clinical_observations FOR INSERT
      WITH CHECK (
        source = 'patient_reported'
        AND verification_status = 'unconfirmed'
        AND recorded_by::text = public.medisentry_current_user_id()
        AND public.medisentry_patient_user_link_can_access_patient(patient_id::text, organization_id::text)
      )
    """)

    # Only reviewed/closed safety notices are exposed by the patient portal API.
    op.execute("""
      CREATE POLICY assessments_verified_patient_self_select
      ON public.assessments FOR SELECT
      USING (public.medisentry_patient_user_link_can_access_patient(patient_id::text))
    """)
    op.execute("""
      CREATE POLICY alerts_verified_patient_self_select
      ON public.alerts FOR SELECT
      USING (
        review_status IN ('acknowledged', 'resolved')
        AND EXISTS (
          SELECT 1 FROM public.assessments a
          WHERE a.id = alerts.assessment_id
            AND public.medisentry_patient_user_link_can_access_patient(a.patient_id::text)
        )
      )
    """)

    # Append-only audit event for a patient's own reported clinical context.
    op.execute("""
      CREATE POLICY audit_events_patient_context_self_insert
      ON public.audit_events FOR INSERT
      WITH CHECK (
        actor_user_id::text = public.medisentry_current_user_id()
        AND patient_id IS NOT NULL
        AND organization_id IS NOT NULL
        AND public.medisentry_patient_user_link_can_access_patient(patient_id::text, organization_id::text)
        AND (
          (action = 'patient_reported_health_context' AND (
            (target_type = 'patient_condition' AND EXISTS (
              SELECT 1 FROM public.patient_conditions r
              WHERE r.id::text = target_id AND r.patient_id::text = audit_events.patient_id::text
                AND r.recorded_by::text = public.medisentry_current_user_id()
                AND r.source = 'patient_reported' AND r.verification_status = 'unconfirmed'))
            OR (target_type = 'patient_allergy' AND EXISTS (
              SELECT 1 FROM public.patient_allergies r
              WHERE r.id::text = target_id AND r.patient_id::text = audit_events.patient_id::text
                AND r.recorded_by::text = public.medisentry_current_user_id()
                AND r.source = 'patient_reported' AND r.verification_status = 'unconfirmed'))
            OR (target_type = 'clinical_observation' AND EXISTS (
              SELECT 1 FROM public.clinical_observations r
              WHERE r.id::text = target_id AND r.patient_id::text = audit_events.patient_id::text
                AND r.recorded_by::text = public.medisentry_current_user_id()
                AND r.source = 'patient_reported' AND r.verification_status = 'unconfirmed'))
          ))
          OR (action = 'create' AND target_type = 'patient_document' AND EXISTS (
            SELECT 1 FROM public.patient_documents d
            WHERE d.id::text = target_id AND d.patient_id::text = audit_events.patient_id::text
              AND d.uploaded_by::text = public.medisentry_current_user_id()))
          OR (action = 'create' AND target_type = 'prescription_job' AND EXISTS (
            SELECT 1 FROM public.prescription_processing_jobs j
            WHERE j.id::text = target_id AND j.patient_id::text = audit_events.patient_id::text
              AND j.requested_by::text = public.medisentry_current_user_id()))
        )
      )
    """)


def downgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    for table in ("patient_medications", "patient_documents", "patient_conditions", "patient_allergies", "clinical_observations"):
        op.execute(f'DROP POLICY IF EXISTS {table}_verified_patient_self_select ON public."{table}"')
    op.execute("DROP POLICY IF EXISTS patient_documents_verified_patient_self_insert ON public.patient_documents")
    op.execute("DROP POLICY IF EXISTS organizations_patient_onboarding_select ON public.organizations")
    op.execute("DROP POLICY IF EXISTS patients_verified_link_self_select ON public.patients")
    op.execute("DROP POLICY IF EXISTS patient_conditions_patient_reported_insert ON public.patient_conditions")
    op.execute("DROP POLICY IF EXISTS patient_allergies_patient_reported_insert ON public.patient_allergies")
    op.execute("DROP POLICY IF EXISTS clinical_observations_patient_reported_insert ON public.clinical_observations")
    op.execute("DROP POLICY IF EXISTS assessments_verified_patient_self_select ON public.assessments")
    op.execute("DROP POLICY IF EXISTS alerts_verified_patient_self_select ON public.alerts")
    op.execute("DROP POLICY IF EXISTS audit_events_patient_context_self_insert ON public.audit_events")
    op.execute("DROP FUNCTION IF EXISTS public.medisentry_patient_user_link_can_access_patient(text, text)")
