"""Persistent clinician medication identity reviews and RLS policies.

Revision ID: 0015_identity_reviews
Revises: 0014_supp_248k_search
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.db.mixins import GUID

revision = "0015_identity_reviews"
down_revision = "0014_supp_248k_search"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "medication_identity_reviews",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("organization_id", GUID(), nullable=True),
        sa.Column("patient_id", GUID(), nullable=True),
        sa.Column("patient_medication_id", GUID(), nullable=True),
        sa.Column("raw_input", sa.String(255), nullable=False),
        sa.Column("decision", sa.String(24), nullable=False),
        sa.Column("target_type", sa.String(24), nullable=True),
        sa.Column("target_id", GUID(), nullable=True),
        sa.Column("catalogue_version_id", GUID(), nullable=True),
        sa.Column("resolver_outcome", sa.String(32), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("reviewed_by", GUID(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["patient_id"], ["patients.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["patient_medication_id"], ["patient_medications.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["catalogue_version_id"], ["medication_catalogue_versions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["reviewed_by"], ["profiles.id"], ondelete="SET NULL"),
        sa.CheckConstraint(
            "decision IN ('confirmed', 'rejected', 'needs_review')",
            name="ck_medication_identity_review_decision",
        ),
        sa.CheckConstraint(
            "target_type IS NULL OR target_type IN ('product', 'concept', 'ingredient')",
            name="ck_medication_identity_review_target_type",
        ),
    )
    op.create_index("ix_medication_identity_reviews_org", "medication_identity_reviews", ["organization_id", "reviewed_at"])
    op.create_index("ix_medication_identity_reviews_patient", "medication_identity_reviews", ["patient_id", "reviewed_at"])

    if op.get_bind().dialect.name == "postgresql":
        op.execute('ALTER TABLE public."medication_identity_reviews" ENABLE ROW LEVEL SECURITY')
        op.execute('ALTER TABLE public."medication_identity_reviews" FORCE ROW LEVEL SECURITY')
        op.execute(
            'CREATE POLICY medication_identity_reviews_org_read '
            'ON public."medication_identity_reviews" '
            'FOR SELECT USING (public.medisentry_current_user_id() IS NOT NULL)'
        )


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute('DROP POLICY IF EXISTS medication_identity_reviews_org_read ON public."medication_identity_reviews"')
        op.execute('ALTER TABLE public."medication_identity_reviews" DISABLE ROW LEVEL SECURITY')

    op.drop_index("ix_medication_identity_reviews_patient", table_name="medication_identity_reviews")
    op.drop_index("ix_medication_identity_reviews_org", table_name="medication_identity_reviews")
    op.drop_table("medication_identity_reviews")
