"""private patient documents, storage policies and immutable audit trail

Revision ID: 0005_storage_audit
Revises: 0004_patient_access_rls
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.db.mixins import GUID

revision = "0005_storage_audit"
down_revision = "0004_patient_access_rls"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "patient_documents",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("organization_id", GUID(), nullable=False),
        sa.Column("patient_id", GUID(), nullable=False),
        sa.Column("uploaded_by", GUID(), nullable=False),
        sa.Column("bucket_id", sa.String(100), nullable=False),
        sa.Column("object_path", sa.String(700), nullable=False),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("content_type", sa.String(120), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256_hex", sa.String(64), nullable=False),
        sa.Column("status", sa.String(20), server_default="active", nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["patient_id"], ["patients.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["uploaded_by"], ["profiles.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("bucket_id", "object_path", name="uq_patient_documents_object"),
        sa.CheckConstraint("size_bytes > 0", name="ck_patient_documents_size_positive"),
        sa.CheckConstraint("status IN ('active', 'deleted', 'quarantined')", name="ck_patient_documents_status"),
    )
    op.create_index("ix_patient_documents_patient_created", "patient_documents", ["patient_id", "created_at"])
    op.create_index("ix_patient_documents_org_status", "patient_documents", ["organization_id", "status"])

    # Extend the centrally seeded permission catalogue and role templates.
    op.execute("""
      INSERT INTO permissions (id, code, description) VALUES
      ('00000000-0000-4000-8000-000000000901','document.read','Read authorized patient documents.'),
      ('00000000-0000-4000-8000-000000000902','document.upload','Upload authorized patient documents.'),
      ('00000000-0000-4000-8000-000000000903','audit.read','Read organization audit history.')
      ON CONFLICT (code) DO NOTHING
    """)
    role_permission_grants = {
        "organization_administrator": ("document.read", "document.upload"),
        "clinician": ("document.read", "document.upload"),
        "reviewer": ("document.read",),
    }
    if op.get_bind().dialect.name == "postgresql":
        for role_key, permission_keys in role_permission_grants.items():
            for permission_key in permission_keys:
                op.execute(sa.text("""
                  INSERT INTO role_permissions (role_id, permission_id)
                  SELECT r.id, p.id FROM roles r, permissions p
                  WHERE r.name=:role_key AND p.code=:permission_key
                    AND NOT EXISTS (SELECT 1 FROM role_permissions rp
                                    WHERE rp.role_id=r.id AND rp.permission_id=p.id)
                """).bindparams(role_key=role_key, permission_key=permission_key))
    else:
        conn = op.get_bind()
        for role_key, permission_keys in role_permission_grants.items():
            role_id = conn.execute(sa.text("SELECT id FROM roles WHERE name=:key LIMIT 1"), {"key": role_key}).scalar()
            if role_id is None:
                continue
            for permission_key in permission_keys:
                permission_id = conn.execute(sa.text("SELECT id FROM permissions WHERE code=:key"), {"key": permission_key}).scalar()
                exists = conn.execute(sa.text("SELECT 1 FROM role_permissions WHERE role_id=:r AND permission_id=:p"), {"r": role_id, "p": permission_id}).scalar()
                if permission_id is not None and exists is None:
                    conn.execute(sa.text("INSERT INTO role_permissions (role_id,permission_id) VALUES (:r,:p)"),
                                 {"r": role_id, "p": permission_id})

    if op.get_bind().dialect.name != "postgresql":
        return

    # Storage authorization is based on auth.uid(), not caller-controlled app.* GUCs.
    op.execute("""
    CREATE OR REPLACE FUNCTION public.medisentry_storage_can_access_patient(
      p_organization_id uuid, p_patient_id uuid, p_level text DEFAULT 'read'
    ) RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER
    SET search_path = pg_catalog, public SET row_security = off
    AS $$
      SELECT EXISTS (
        SELECT 1 FROM public.patients p
        JOIN public.organization_memberships m
          ON m.organization_id=p.organization_id AND m.user_id=auth.uid() AND m.status='active'
        JOIN public.organizations o ON o.id=p.organization_id AND o.status='active'
        WHERE p.id=p_patient_id AND p.organization_id=p_organization_id
          AND EXISTS (
            SELECT 1 FROM public.role_permissions rp
            JOIN public.permissions perm ON perm.id=rp.permission_id
            WHERE rp.role_id=m.role_id
              AND perm.code=CASE WHEN p_level='write' THEN 'document.upload' ELSE 'document.read' END
          )
          AND (
            EXISTS (
              SELECT 1 FROM public.patient_access pa
              WHERE pa.organization_id=p.organization_id
                AND pa.patient_id=p.id
                AND pa.user_id=auth.uid()
                AND pa.revoked_at IS NULL
                AND CASE p_level
                  WHEN 'read' THEN pa.access_level IN ('read','write','care_lead')
                  WHEN 'write' THEN pa.access_level IN ('write','care_lead')
                  ELSE false END
            )
            OR EXISTS (
              SELECT 1 FROM public.patient_care_teams ct
              WHERE ct.organization_id=p.organization_id
                AND ct.patient_id=p.id
                AND ct.user_id=auth.uid()
                AND ct.active=true
                AND (p_level='read' OR ct.role_label IN ('clinician','attending_clinician','pharmacist','care_manager'))
            )
          )
      )
    $$;
    """)
    op.execute("REVOKE ALL ON FUNCTION public.medisentry_storage_can_access_patient(uuid,uuid,text) FROM PUBLIC, anon")
    op.execute("GRANT EXECUTE ON FUNCTION public.medisentry_storage_can_access_patient(uuid,uuid,text) TO authenticated")

    # Private bucket: fixed allowlist and hard provider-side maximum, not only API validation.
    op.execute("""
      INSERT INTO storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
      VALUES ('patient-documents','patient-documents',false,10485760,
        ARRAY['application/pdf','image/jpeg','image/png'])
      ON CONFLICT (id) DO UPDATE SET public=false, file_size_limit=10485760,
        allowed_mime_types=ARRAY['application/pdf','image/jpeg','image/png']
    """)
    op.execute("""
      CREATE POLICY patient_documents_storage_select ON storage.objects
      FOR SELECT TO authenticated USING (
        bucket_id='patient-documents'
        AND array_length(storage.foldername(name),1)>=2
        AND public.medisentry_storage_can_access_patient(
          (storage.foldername(name))[1]::uuid, (storage.foldername(name))[2]::uuid, 'read')
      )
    """)

    # Direct browser INSERT is intentionally not granted. Uploads must pass through
    # FastAPI's content-signature validation and patient-level authorization before
    # the server-only storage credential writes the object.
    op.execute("ALTER TABLE public.patient_documents ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.patient_documents FORCE ROW LEVEL SECURITY")
    op.execute("""
      CREATE POLICY patient_documents_select ON public.patient_documents
      FOR SELECT USING (public.medisentry_can_access_patient(patient_id::text,'read')
        AND organization_id::text=public.medisentry_current_organization_id())
    """)
    op.execute("""
      CREATE POLICY patient_documents_insert ON public.patient_documents
      FOR INSERT WITH CHECK (public.medisentry_can_access_patient(patient_id::text,'write')
        AND organization_id::text=public.medisentry_current_organization_id()
        AND uploaded_by::text=public.medisentry_current_user_id())
    """)
    op.execute("DROP POLICY IF EXISTS audit_events_insert ON public.audit_events")
    op.execute("""
      CREATE POLICY audit_events_insert ON public.audit_events
      FOR INSERT WITH CHECK (
        actor_user_id::text = public.medisentry_current_user_id()
        AND (
          (organization_id IS NULL AND patient_id IS NULL AND action IN ('login','logout'))
          OR (organization_id::text = public.medisentry_current_organization_id()
            AND (patient_id IS NULL OR public.medisentry_can_access_patient(
              patient_id::text,
              CASE WHEN action IN ('read','review') OR current_setting('app.permission', true)='alert.review'
                THEN 'read' ELSE 'write' END)))
        )
      )
    """)

    # Append-only audit events: deny mutation even if a runtime grant is accidentally broad.
    op.execute("""
    CREATE OR REPLACE FUNCTION public.medisentry_reject_audit_mutation()
    RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog,public AS $$
    BEGIN RAISE EXCEPTION 'audit_events are append-only' USING ERRCODE='42501'; END;
    $$;
    """)
    op.execute("""
      CREATE TRIGGER audit_events_immutable
      BEFORE UPDATE OR DELETE ON public.audit_events
      FOR EACH ROW EXECUTE FUNCTION public.medisentry_reject_audit_mutation()
    """)
    op.execute("""
      CREATE TRIGGER audit_events_no_truncate
      BEFORE TRUNCATE ON public.audit_events
      FOR EACH STATEMENT EXECUTE FUNCTION public.medisentry_reject_audit_mutation()
    """)
    op.execute("REVOKE UPDATE, DELETE, TRUNCATE ON public.audit_events FROM PUBLIC, anon, authenticated")


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP POLICY IF EXISTS patient_documents_storage_select ON storage.objects")
        op.execute("DROP POLICY IF EXISTS patient_documents_select ON public.patient_documents")
        op.execute("DROP POLICY IF EXISTS patient_documents_insert ON public.patient_documents")
        op.execute("DROP TRIGGER IF EXISTS audit_events_immutable ON public.audit_events")
        op.execute("DROP TRIGGER IF EXISTS audit_events_no_truncate ON public.audit_events")
        op.execute("DROP FUNCTION IF EXISTS public.medisentry_reject_audit_mutation()")
        op.execute("DROP FUNCTION IF EXISTS public.medisentry_storage_can_access_patient(uuid,uuid,text)")
        op.execute("DROP POLICY IF EXISTS audit_events_insert ON public.audit_events")
        op.execute("""
          CREATE POLICY audit_events_insert ON public.audit_events
          FOR INSERT WITH CHECK (organization_id::text = public.medisentry_current_organization_id()
            AND actor_user_id::text = public.medisentry_current_user_id()
            AND (patient_id IS NULL OR public.medisentry_can_access_patient(
              patient_id::text, CASE WHEN current_setting('app.permission', true)='alert.review'
                THEN 'read' ELSE 'write' END)))
        """)
        op.execute("""
          DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM storage.objects WHERE bucket_id='patient-documents') THEN
              RAISE EXCEPTION 'Cannot downgrade: patient documents still exist in private storage';
            END IF;
            DELETE FROM storage.buckets WHERE id='patient-documents';
          END $$;
        """)
    op.drop_index("ix_patient_documents_org_status", table_name="patient_documents")
    op.drop_index("ix_patient_documents_patient_created", table_name="patient_documents")
    op.drop_table("patient_documents")
    op.execute("DELETE FROM role_permissions WHERE permission_id IN (SELECT id FROM permissions WHERE code IN ('document.read','document.upload'))")
    op.execute("DELETE FROM permissions WHERE code IN ('document.read','document.upload')")
