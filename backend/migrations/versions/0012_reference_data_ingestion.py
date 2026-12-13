"""Reference data ingestion staging tables and RLS policies.

Revision ID: 0012_reference_ingestion
Revises: 0011_terminology_standards
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.db.mixins import GUID

revision = "0012_reference_ingestion"
down_revision = "0011_terminology_standards"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "catalogue_import_batches",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("catalogue_version_id", GUID(), nullable=True),
        sa.Column("source_name", sa.String(128), nullable=False),
        sa.Column("source_release", sa.String(128), nullable=True),
        sa.Column("source_uri", sa.Text(), nullable=True),
        sa.Column("checksum_sha256", sa.String(64), nullable=True),
        sa.Column("status", sa.String(24), server_default="pending", nullable=False),
        sa.Column("dry_run", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("total_rows", sa.Integer(), server_default="0", nullable=False),
        sa.Column("valid_rows", sa.Integer(), server_default="0", nullable=False),
        sa.Column("rejected_rows", sa.Integer(), server_default="0", nullable=False),
        sa.Column("conflict_rows", sa.Integer(), server_default="0", nullable=False),
        sa.Column("created_entities", sa.Integer(), server_default="0", nullable=False),
        sa.Column("updated_entities", sa.Integer(), server_default="0", nullable=False),
        sa.Column("skipped_entities", sa.Integer(), server_default="0", nullable=False),
        sa.Column("summary_json", sa.Text(), server_default="{}", nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("initiated_by", GUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["catalogue_version_id"], ["medication_catalogue_versions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["initiated_by"], ["profiles.id"], ondelete="SET NULL"),
        sa.CheckConstraint(
            "status IN ('pending', 'staged', 'validated', 'previewed', 'dry_run', 'committed', 'failed')",
            name="ck_catalogue_import_batches_status",
        ),
    )
    op.create_index("ix_catalogue_import_batches_source", "catalogue_import_batches", ["source_name", "created_at"])
    op.create_index("ix_catalogue_import_batches_version", "catalogue_import_batches", ["catalogue_version_id"])

    op.create_table(
        "catalogue_staging_records",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("batch_id", GUID(), nullable=False),
        sa.Column("row_number", sa.Integer(), nullable=False),
        sa.Column("source_record_id", sa.String(128), nullable=False),
        sa.Column("record_checksum", sa.String(64), nullable=False),
        sa.Column("raw_payload_json", sa.Text(), nullable=False),
        sa.Column("normalized_payload_json", sa.Text(), nullable=True),
        sa.Column("validation_status", sa.String(24), server_default="pending", nullable=False),
        sa.Column("commit_action", sa.String(24), server_default="pending", nullable=False),
        sa.Column("validation_errors_json", sa.Text(), server_default="[]", nullable=False),
        sa.Column("conflict_details_json", sa.Text(), nullable=True),
        sa.Column("target_product_id", GUID(), nullable=True),
        sa.Column("target_concept_id", GUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["batch_id"], ["catalogue_import_batches.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["target_product_id"], ["medication_products.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["target_concept_id"], ["medication_concepts.id"], ondelete="SET NULL"),
        sa.CheckConstraint(
            "validation_status IN ('pending', 'valid', 'rejected', 'conflict')",
            name="ck_catalogue_staging_validation_status",
        ),
        sa.CheckConstraint(
            "commit_action IN ('pending', 'insert', 'update', 'skip', 'conflict', 'rejected')",
            name="ck_catalogue_staging_commit_action",
        ),
    )
    op.create_index("ix_catalogue_staging_batch_row", "catalogue_staging_records", ["batch_id", "row_number"])
    op.create_index("ix_catalogue_staging_batch_status", "catalogue_staging_records", ["batch_id", "validation_status"])
    op.create_index("ix_catalogue_staging_source_id", "catalogue_staging_records", ["source_record_id"])

    if op.get_bind().dialect.name == "postgresql":
        for table in ("catalogue_import_batches", "catalogue_staging_records"):
            op.execute(f'ALTER TABLE public."{table}" ENABLE ROW LEVEL SECURITY')
            op.execute(f'ALTER TABLE public."{table}" FORCE ROW LEVEL SECURITY')
            op.execute(f'''CREATE POLICY {table}_read_catalogue ON public."{table}"
              FOR SELECT USING (public.medisentry_current_user_id() IS NOT NULL)''')


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        for table in ("catalogue_staging_records", "catalogue_import_batches"):
            op.execute(f'DROP POLICY IF EXISTS {table}_read_catalogue ON public."{table}"')
            op.execute(f'ALTER TABLE public."{table}" DISABLE ROW LEVEL SECURITY')

    op.drop_index("ix_catalogue_staging_source_id", table_name="catalogue_staging_records")
    op.drop_index("ix_catalogue_staging_batch_status", table_name="catalogue_staging_records")
    op.drop_index("ix_catalogue_staging_batch_row", table_name="catalogue_staging_records")
    op.drop_table("catalogue_staging_records")

    op.drop_index("ix_catalogue_import_batches_version", table_name="catalogue_import_batches")
    op.drop_index("ix_catalogue_import_batches_source", table_name="catalogue_import_batches")
    op.drop_table("catalogue_import_batches")
