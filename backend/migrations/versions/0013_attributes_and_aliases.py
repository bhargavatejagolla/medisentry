"""Phase 4.6 & 4.7 product attribute intelligence and alias catalogue tables.

Revision ID: 0013_attributes_and_aliases
Revises: 0012_reference_ingestion
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.db.mixins import GUID

revision = "0013_attributes_and_aliases"
down_revision = "0012_reference_ingestion"
branch_labels = None
depends_on = None

_NEW_TABLES = (
    "dosage_form_terms",
    "route_terms",
    "release_characteristic_terms",
    "product_ingredient_strengths",
    "product_attribute_evidence",
    "medication_aliases",
    "medication_alias_evidence",
    "medication_alias_suggestions",
)


def upgrade() -> None:
    op.create_table(
        "dosage_form_terms",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("code", sa.String(64), nullable=False),
        sa.Column("canonical_name", sa.String(128), nullable=False),
        sa.Column("parent_code", sa.String(64), nullable=True),
        sa.Column("synonyms_json", sa.Text(), server_default="[]", nullable=False),
        sa.Column("source_system", sa.String(64), nullable=True),
        sa.Column("source_code", sa.String(64), nullable=True),
        sa.Column("verification_status", sa.String(24), server_default="verified", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code", name="uq_dosage_form_terms_code"),
        sa.CheckConstraint(
            "verification_status IN ('verified', 'provisional', 'conflicting', 'rejected')",
            name="ck_dosage_form_terms_status",
        ),
    )

    op.create_table(
        "route_terms",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("code", sa.String(64), nullable=False),
        sa.Column("canonical_name", sa.String(128), nullable=False),
        sa.Column("synonyms_json", sa.Text(), server_default="[]", nullable=False),
        sa.Column("source_system", sa.String(64), nullable=True),
        sa.Column("source_code", sa.String(64), nullable=True),
        sa.Column("verification_status", sa.String(24), server_default="verified", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code", name="uq_route_terms_code"),
        sa.CheckConstraint(
            "verification_status IN ('verified', 'provisional', 'conflicting', 'rejected')",
            name="ck_route_terms_status",
        ),
    )

    op.create_table(
        "release_characteristic_terms",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("code", sa.String(64), nullable=False),
        sa.Column("canonical_name", sa.String(128), nullable=False),
        sa.Column("synonyms_json", sa.Text(), server_default="[]", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code", name="uq_release_characteristic_terms_code"),
    )

    with op.batch_alter_table("medication_products") as batch_op:
        batch_op.add_column(sa.Column("dosage_form_id", GUID(), nullable=True))
        batch_op.add_column(sa.Column("route_id", GUID(), nullable=True))
        batch_op.add_column(sa.Column("release_characteristic_id", GUID(), nullable=True))
        batch_op.add_column(
            sa.Column("attribute_completeness_status", sa.String(24), server_default="unknown", nullable=False)
        )
        batch_op.create_foreign_key(
            "fk_medication_products_dosage_form", "dosage_form_terms", ["dosage_form_id"], ["id"], ondelete="RESTRICT"
        )
        batch_op.create_foreign_key(
            "fk_medication_products_route", "route_terms", ["route_id"], ["id"], ondelete="RESTRICT"
        )
        batch_op.create_foreign_key(
            "fk_medication_products_release",
            "release_characteristic_terms",
            ["release_characteristic_id"],
            ["id"],
            ondelete="RESTRICT",
        )

    op.create_table(
        "product_ingredient_strengths",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("product_id", GUID(), nullable=False),
        sa.Column("ingredient_id", GUID(), nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False),
        sa.Column("raw_strength_text", sa.String(128), nullable=True),
        sa.Column("raw_strength_value", sa.Numeric(14, 6), nullable=True),
        sa.Column("raw_strength_unit", sa.String(32), nullable=True),
        sa.Column("normalized_strength_value", sa.Numeric(14, 6), nullable=True),
        sa.Column("normalized_strength_unit", sa.String(32), nullable=True),
        sa.Column("denominator_value", sa.Numeric(14, 6), nullable=True),
        sa.Column("denominator_unit", sa.String(32), nullable=True),
        sa.Column("normalized_concentration_value", sa.Numeric(14, 6), nullable=True),
        sa.Column("normalized_concentration_unit", sa.String(48), nullable=True),
        sa.Column("strength_basis", sa.String(32), server_default="per_unit", nullable=False),
        sa.Column("is_concentration", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("verification_status", sa.String(24), server_default="provisional", nullable=False),
        sa.Column("source_name", sa.String(128), nullable=True),
        sa.Column("source_record_id", sa.String(128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["product_id"], ["medication_products.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["ingredient_id"], ["medication_ingredients.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("product_id", "ingredient_id", name="uq_product_ingredient_strength_pair"),
        sa.CheckConstraint(
            "verification_status IN ('verified', 'provisional', 'missing', 'conflicting', 'unsupported', 'rejected')",
            name="ck_product_ingredient_strength_status",
        ),
    )
    op.create_index("ix_product_ingredient_strengths_product", "product_ingredient_strengths", ["product_id"])

    op.create_table(
        "product_attribute_evidence",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("product_id", GUID(), nullable=False),
        sa.Column("attribute_name", sa.String(64), nullable=False),
        sa.Column("raw_value", sa.Text(), nullable=True),
        sa.Column("proposed_canonical_value", sa.String(255), nullable=True),
        sa.Column("source_name", sa.String(128), nullable=False),
        sa.Column("source_record_id", sa.String(128), nullable=True),
        sa.Column("mapping_method", sa.String(64), server_default="source_asserted", nullable=False),
        sa.Column("verification_status", sa.String(24), server_default="provisional", nullable=False),
        sa.Column("reviewed_by", GUID(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["product_id"], ["medication_products.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["reviewed_by"], ["profiles.id"], ondelete="SET NULL"),
        sa.CheckConstraint(
            "verification_status IN ('verified', 'provisional', 'missing', 'conflicting', 'unsupported', 'rejected')",
            name="ck_product_attr_evidence_status",
        ),
    )
    op.create_index("ix_product_attr_evidence_product_attr", "product_attribute_evidence", ["product_id", "attribute_name"])

    op.create_table(
        "medication_aliases",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("alias_text", sa.String(255), nullable=False),
        sa.Column("normalized_alias", sa.String(255), nullable=False),
        sa.Column("alias_type", sa.String(32), nullable=False),
        sa.Column("target_type", sa.String(24), nullable=False),
        sa.Column("ingredient_id", GUID(), nullable=True),
        sa.Column("concept_id", GUID(), nullable=True),
        sa.Column("product_id", GUID(), nullable=True),
        sa.Column("manufacturer_id", GUID(), nullable=True),
        sa.Column("dosage_form_id", GUID(), nullable=True),
        sa.Column("language_code", sa.String(16), server_default="en", nullable=False),
        sa.Column("region_code", sa.String(16), nullable=True),
        sa.Column("source_name", sa.String(128), nullable=False),
        sa.Column("source_record_id", sa.String(128), nullable=True),
        sa.Column("verification_status", sa.String(24), server_default="provisional", nullable=False),
        sa.Column("approval_status", sa.String(24), server_default="pending", nullable=False),
        sa.Column("confidence", sa.Float(), server_default="1.0", nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=True),
        sa.Column("valid_until", sa.Date(), nullable=True),
        sa.Column("catalogue_version_id", GUID(), nullable=True),
        sa.Column("reviewed_by", GUID(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["ingredient_id"], ["medication_ingredients.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["concept_id"], ["medication_concepts.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["product_id"], ["medication_products.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["manufacturer_id"], ["medication_manufacturers.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["dosage_form_id"], ["dosage_form_terms.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["catalogue_version_id"], ["medication_catalogue_versions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["reviewed_by"], ["profiles.id"], ondelete="SET NULL"),
        sa.CheckConstraint(
            "(CASE WHEN ingredient_id IS NOT NULL THEN 1 ELSE 0 END + CASE WHEN concept_id IS NOT NULL THEN 1 ELSE 0 END + CASE WHEN product_id IS NOT NULL THEN 1 ELSE 0 END + CASE WHEN manufacturer_id IS NOT NULL THEN 1 ELSE 0 END + CASE WHEN dosage_form_id IS NOT NULL THEN 1 ELSE 0 END) = 1",
            name="ck_medication_alias_exactly_one_target",
        ),
        sa.CheckConstraint(
            "target_type IN ('ingredient', 'concept', 'product', 'manufacturer', 'dosage_form')",
            name="ck_medication_alias_target_type",
        ),
        sa.CheckConstraint(
            "alias_type IN ('generic_synonym', 'brand_alias', 'spelling_variant', 'abbreviation', 'regional_name', 'manufacturer_name', 'source_alias', 'curated_misspelling', 'historical_name')",
            name="ck_medication_alias_type",
        ),
        sa.CheckConstraint(
            "verification_status IN ('verified', 'provisional', 'suggested', 'conflicting', 'rejected', 'retired', 'expired')",
            name="ck_medication_alias_verification_status",
        ),
        sa.CheckConstraint(
            "approval_status IN ('approved', 'pending', 'rejected', 'retired')",
            name="ck_medication_alias_approval_status",
        ),
    )
    op.create_index("ix_medication_aliases_normalized", "medication_aliases", ["normalized_alias"])
    op.create_index("ix_medication_aliases_product", "medication_aliases", ["product_id"])
    op.create_index("ix_medication_aliases_ingredient", "medication_aliases", ["ingredient_id"])
    op.create_index("ix_medication_aliases_concept", "medication_aliases", ["concept_id"])

    op.create_table(
        "medication_alias_evidence",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("alias_id", GUID(), nullable=False),
        sa.Column("evidence_type", sa.String(64), nullable=False),
        sa.Column("source_name", sa.String(128), nullable=False),
        sa.Column("source_record_id", sa.String(128), nullable=True),
        sa.Column("source_url", sa.String(512), nullable=True),
        sa.Column("evidence_value", sa.Text(), nullable=True),
        sa.Column("verification_method", sa.String(64), nullable=False),
        sa.Column("confidence", sa.Float(), server_default="1.0", nullable=False),
        sa.Column("reviewed_by", GUID(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["alias_id"], ["medication_aliases.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["reviewed_by"], ["profiles.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_medication_alias_evidence_alias", "medication_alias_evidence", ["alias_id"])

    op.create_table(
        "medication_alias_suggestions",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("proposed_alias", sa.String(255), nullable=False),
        sa.Column("normalized_alias", sa.String(255), nullable=False),
        sa.Column("alias_type", sa.String(32), nullable=False),
        sa.Column("target_type", sa.String(24), nullable=False),
        sa.Column("target_id", GUID(), nullable=False),
        sa.Column("suggestion_method", sa.String(64), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("source_name", sa.String(128), nullable=False),
        sa.Column("review_status", sa.String(24), server_default="pending", nullable=False),
        sa.Column("promoted_alias_id", GUID(), nullable=True),
        sa.Column("reviewed_by", GUID(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["promoted_alias_id"], ["medication_aliases.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["reviewed_by"], ["profiles.id"], ondelete="SET NULL"),
        sa.CheckConstraint(
            "review_status IN ('pending', 'approved', 'rejected')",
            name="ck_medication_alias_suggestions_status",
        ),
    )
    op.create_index("ix_medication_alias_suggestions_norm", "medication_alias_suggestions", ["normalized_alias"])

    if op.get_bind().dialect.name == "postgresql":
        for table in _NEW_TABLES:
            op.execute(f'ALTER TABLE public."{table}" ENABLE ROW LEVEL SECURITY')
            op.execute(f'ALTER TABLE public."{table}" FORCE ROW LEVEL SECURITY')
            op.execute(f'''CREATE POLICY {table}_read_catalogue ON public."{table}"
              FOR SELECT USING (public.medisentry_current_user_id() IS NOT NULL)''')


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        for table in reversed(_NEW_TABLES):
            op.execute(f'DROP POLICY IF EXISTS {table}_read_catalogue ON public."{table}"')
            op.execute(f'ALTER TABLE public."{table}" DISABLE ROW LEVEL SECURITY')

    op.drop_index("ix_medication_alias_suggestions_norm", table_name="medication_alias_suggestions")
    op.drop_table("medication_alias_suggestions")

    op.drop_index("ix_medication_alias_evidence_alias", table_name="medication_alias_evidence")
    op.drop_table("medication_alias_evidence")

    op.drop_index("ix_medication_aliases_concept", table_name="medication_aliases")
    op.drop_index("ix_medication_aliases_ingredient", table_name="medication_aliases")
    op.drop_index("ix_medication_aliases_product", table_name="medication_aliases")
    op.drop_index("ix_medication_aliases_normalized", table_name="medication_aliases")
    op.drop_table("medication_aliases")

    op.drop_index("ix_product_attr_evidence_product_attr", table_name="product_attribute_evidence")
    op.drop_table("product_attribute_evidence")

    op.drop_index("ix_product_ingredient_strengths_product", table_name="product_ingredient_strengths")
    op.drop_table("product_ingredient_strengths")

    with op.batch_alter_table("medication_products") as batch_op:
        batch_op.drop_constraint("fk_medication_products_release", type_="foreignkey")
        batch_op.drop_constraint("fk_medication_products_route", type_="foreignkey")
        batch_op.drop_constraint("fk_medication_products_dosage_form", type_="foreignkey")
        batch_op.drop_column("attribute_completeness_status")
        batch_op.drop_column("release_characteristic_id")
        batch_op.drop_column("route_id")
        batch_op.drop_column("dosage_form_id")

    op.drop_table("release_characteristic_terms")
    op.drop_table("route_terms")
    op.drop_table("dosage_form_terms")
