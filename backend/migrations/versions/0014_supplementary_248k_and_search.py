"""Supplementary 248K enrichment table, pg_trgm search indexes, and RLS.

Revision ID: 0014_supp_248k_search
Revises: 0013_attributes_and_aliases
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.db.mixins import GUID

revision = "0014_supp_248k_search"
down_revision = "0013_attributes_and_aliases"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "medication_supplementary_profiles",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("source_name", sa.String(128), nullable=False),
        sa.Column("source_record_id", sa.String(128), nullable=False),
        sa.Column("raw_name", sa.String(255), nullable=False),
        sa.Column("normalized_name", sa.String(255), nullable=False),
        sa.Column("matched_product_id", GUID(), nullable=True),
        sa.Column("match_status", sa.String(24), server_default="unmatched", nullable=False),
        sa.Column("match_confidence", sa.Float(), nullable=True),
        sa.Column("substitutes_json", sa.Text(), server_default="[]", nullable=False),
        sa.Column("side_effects_json", sa.Text(), server_default="[]", nullable=False),
        sa.Column("uses_json", sa.Text(), server_default="[]", nullable=False),
        sa.Column("chemical_class", sa.String(128), nullable=True),
        sa.Column("therapeutic_class", sa.String(128), nullable=True),
        sa.Column("action_class", sa.String(128), nullable=True),
        sa.Column("habit_forming", sa.Boolean(), nullable=True),
        sa.Column("catalogue_version_id", GUID(), nullable=True),
        sa.Column(
            "disclaimer",
            sa.Text(),
            server_default="Supplementary information only; substitute names are unverified candidates and not clinically approved substitutions.",
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["matched_product_id"], ["medication_products.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["catalogue_version_id"], ["medication_catalogue_versions.id"], ondelete="RESTRICT"),
        sa.CheckConstraint(
            "match_status IN ('matched', 'ambiguous', 'unmatched')",
            name="ck_medication_supp_match_status",
        ),
    )
    op.create_index("ix_medication_supp_norm_name", "medication_supplementary_profiles", ["normalized_name"])
    op.create_index("ix_medication_supp_product", "medication_supplementary_profiles", ["matched_product_id"])
    op.create_index(
        "ix_medication_supp_source_rec", "medication_supplementary_profiles", ["source_name", "source_record_id"]
    )

    if op.get_bind().dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_medication_products_norm_trgm "
            "ON public.medication_products USING gin (normalized_product_name gin_trgm_ops)"
        )
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_medication_ingredients_norm_trgm "
            "ON public.medication_ingredients USING gin (normalized_name gin_trgm_ops)"
        )
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_medication_aliases_norm_trgm "
            "ON public.medication_aliases USING gin (normalized_alias gin_trgm_ops)"
        )
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_medication_supp_norm_trgm "
            "ON public.medication_supplementary_profiles USING gin (normalized_name gin_trgm_ops)"
        )
        op.execute('ALTER TABLE public."medication_supplementary_profiles" ENABLE ROW LEVEL SECURITY')
        op.execute('ALTER TABLE public."medication_supplementary_profiles" FORCE ROW LEVEL SECURITY')
        op.execute(
            'CREATE POLICY medication_supplementary_profiles_read_catalogue '
            'ON public."medication_supplementary_profiles" '
            'FOR SELECT USING (public.medisentry_current_user_id() IS NOT NULL)'
        )


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute(
            'DROP POLICY IF EXISTS medication_supplementary_profiles_read_catalogue '
            'ON public."medication_supplementary_profiles"'
        )
        op.execute('ALTER TABLE public."medication_supplementary_profiles" DISABLE ROW LEVEL SECURITY')
        op.execute("DROP INDEX IF EXISTS public.ix_medication_supp_norm_trgm")
        op.execute("DROP INDEX IF EXISTS public.ix_medication_aliases_norm_trgm")
        op.execute("DROP INDEX IF EXISTS public.ix_medication_ingredients_norm_trgm")
        op.execute("DROP INDEX IF EXISTS public.ix_medication_products_norm_trgm")

    op.drop_index("ix_medication_supp_source_rec", table_name="medication_supplementary_profiles")
    op.drop_index("ix_medication_supp_product", table_name="medication_supplementary_profiles")
    op.drop_index("ix_medication_supp_norm_name", table_name="medication_supplementary_profiles")
    op.drop_table("medication_supplementary_profiles")
