"""Medication catalogue architecture: version provenance, typed concepts and identifiers.

Revision ID: 0010_medication_catalogue
Revises: 0009_reconciliation_workflow
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

import app.db.mixins

revision: str = "0010_medication_catalogue"
down_revision: str | Sequence[str] | None = "0009_reconciliation_workflow"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _add_check(table: str, name: str, condition: str) -> None:
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        with op.batch_alter_table(table, recreate="always") as batch_op:
            batch_op.create_check_constraint(name, condition)
    else:
        op.create_check_constraint(name, table, condition)


def _drop_check(table: str, name: str) -> None:
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        with op.batch_alter_table(table, recreate="always") as batch_op:
            batch_op.drop_constraint(name, type_="check")
    else:
        op.drop_constraint(name, table, type_="check")


def _add_fk(table: str, name: str, referent: str, local_col: str, remote_col: str) -> None:
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        with op.batch_alter_table(table, recreate="always") as batch_op:
            batch_op.create_foreign_key(name, referent, [local_col], [remote_col], ondelete="RESTRICT")
    else:
        op.create_foreign_key(name, table, referent, [local_col], [remote_col], ondelete="RESTRICT")


def _drop_fk(table: str, name: str) -> None:
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        with op.batch_alter_table(table, recreate="always") as batch_op:
            batch_op.drop_constraint(name, type_="foreignkey")
    else:
        op.drop_constraint(name, table, type_="foreignkey")


def upgrade() -> None:
    # A catalogue release is a governed import/publish unit, not just a label.
    op.add_column("medication_catalogue_versions", sa.Column("source_release", sa.String(128), nullable=True))
    op.add_column("medication_catalogue_versions", sa.Column("source_url", sa.Text(), nullable=True))
    op.add_column("medication_catalogue_versions", sa.Column("license_name", sa.String(255), nullable=True))
    op.add_column("medication_catalogue_versions", sa.Column("checksum_sha256", sa.String(64), nullable=True))
    op.add_column("medication_catalogue_versions", sa.Column("status", sa.String(24), server_default="draft", nullable=False))
    op.add_column("medication_catalogue_versions", sa.Column("imported_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("medication_catalogue_versions", sa.Column("published_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("medication_catalogue_versions", sa.Column("metadata_json", sa.Text(), server_default="{}", nullable=False))
    op.execute("UPDATE medication_catalogue_versions SET status = 'published' WHERE is_active = true")
    _add_check("medication_catalogue_versions", "ck_medication_catalogue_versions_status", "status IN ('draft', 'validated', 'published', 'retired')")
    _add_check("medication_catalogue_versions", "ck_medication_catalogue_active_is_published", "(NOT is_active) OR status = 'published'")
    op.create_index("uq_medication_catalogue_one_active_per_source", "medication_catalogue_versions", ["source_name"], unique=True, postgresql_where=sa.text("is_active = true"), sqlite_where=sa.text("is_active = 1"))

    op.add_column("medication_ingredients", sa.Column("normalized_name", sa.String(255), nullable=True))
    op.add_column("medication_ingredients", sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False))

    op.add_column("medication_concepts", sa.Column("stable_key", sa.String(128), nullable=True))
    op.add_column("medication_concepts", sa.Column("normalized_name", sa.String(255), nullable=True))
    op.add_column("medication_concepts", sa.Column("strength_value", sa.Numeric(14, 6), nullable=True))
    op.add_column("medication_concepts", sa.Column("strength_unit", sa.String(32), nullable=True))
    op.add_column("medication_concepts", sa.Column("concentration_value", sa.Numeric(14, 6), nullable=True))
    op.add_column("medication_concepts", sa.Column("concentration_unit", sa.String(32), nullable=True))
    op.add_column("medication_concepts", sa.Column("denominator_value", sa.Numeric(14, 6), nullable=True))
    op.add_column("medication_concepts", sa.Column("denominator_unit", sa.String(32), nullable=True))
    op.add_column("medication_concepts", sa.Column("dosage_form_code", sa.String(64), nullable=True))
    op.add_column("medication_concepts", sa.Column("route_code", sa.String(64), nullable=True))
    op.add_column("medication_concepts", sa.Column("release_characteristic", sa.String(64), nullable=True))
    op.add_column("medication_concepts", sa.Column("concept_type", sa.String(32), server_default="clinical_drug", nullable=False))
    op.add_column("medication_concepts", sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False))
    _add_check("medication_concepts", "ck_medication_concepts_type", "concept_type IN ('ingredient_only', 'clinical_drug', 'branded_drug', 'packaged_product')")
    _add_check("medication_concepts", "ck_medication_concepts_positive_strength", "(strength_value IS NULL OR strength_value > 0) AND (concentration_value IS NULL OR concentration_value > 0) AND (denominator_value IS NULL OR denominator_value > 0)")
    op.create_index(
        "uq_medication_concepts_version_stable_key",
        "medication_concepts",
        ["catalogue_version_id", "stable_key"],
        unique=True,
        postgresql_where=sa.text("stable_key IS NOT NULL"),
        sqlite_where=sa.text("stable_key IS NOT NULL"),
    )

    op.add_column("medication_concept_ingredients", sa.Column("amount_value", sa.Numeric(14, 6), nullable=True))
    op.add_column("medication_concept_ingredients", sa.Column("amount_unit", sa.String(32), nullable=True))
    op.add_column("medication_concept_ingredients", sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False))
    op.add_column("medication_concept_ingredients", sa.Column("ingredient_role", sa.String(24), server_default="active", nullable=False))
    op.execute("UPDATE medication_concept_ingredients SET ingredient_role = CASE WHEN is_active_ingredient THEN 'active' ELSE 'inactive' END")
    _add_check("medication_concept_ingredients", "ck_medication_concept_ingredients_role", "ingredient_role IN ('active', 'inactive', 'excipient')")
    _add_check("medication_concept_ingredients", "ck_medication_concept_ingredients_active_role_consistent", "is_active_ingredient = (ingredient_role = 'active')")

    op.create_table(
        "medication_manufacturers",
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("normalized_name", sa.String(255), nullable=False),
        sa.Column("country_code", sa.String(2), nullable=True),
        sa.Column("source_name", sa.String(128), nullable=True),
        sa.Column("id", app.db.mixins.GUID(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("normalized_name", name="uq_medication_manufacturers_normalized_name"),
    )

    op.add_column("medication_products", sa.Column("normalized_product_name", sa.String(255), nullable=True))
    op.add_column("medication_products", sa.Column("manufacturer_id", app.db.mixins.GUID(length=36), nullable=True))
    op.add_column("medication_products", sa.Column("catalogue_version_id", app.db.mixins.GUID(length=36), nullable=True))
    op.add_column("medication_products", sa.Column("packaging_description", sa.Text(), nullable=True))
    op.add_column("medication_products", sa.Column("product_status", sa.String(24), server_default="active", nullable=False))
    _add_check("medication_products", "ck_medication_products_status", "product_status IN ('active', 'inactive', 'discontinued', 'unknown')")
    _add_fk("medication_products", "fk_med_products_mfr", "medication_manufacturers", "manufacturer_id", "id")
    _add_fk("medication_products", "fk_med_products_catver", "medication_catalogue_versions", "catalogue_version_id", "id")
    op.create_index("ix_medication_products_normalized_name", "medication_products", ["normalized_product_name"])

    # One identifier row has exactly one FK-backed target; this avoids unsafe polymorphic IDs.
    op.create_table(
        "medication_identifiers",
        sa.Column("ingredient_id", app.db.mixins.GUID(length=36), nullable=True),
        sa.Column("concept_id", app.db.mixins.GUID(length=36), nullable=True),
        sa.Column("product_id", app.db.mixins.GUID(length=36), nullable=True),
        sa.Column("catalogue_version_id", app.db.mixins.GUID(length=36), nullable=True),
        sa.Column("terminology_system", sa.String(64), nullable=False),
        sa.Column("terminology_code", sa.String(128), nullable=False),
        sa.Column("display", sa.String(255), nullable=True),
        sa.Column("source_name", sa.String(128), nullable=False),
        sa.Column("source_release", sa.String(128), nullable=True),
        sa.Column("is_preferred", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("id", app.db.mixins.GUID(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "(CASE WHEN ingredient_id IS NOT NULL THEN 1 ELSE 0 END + CASE WHEN concept_id IS NOT NULL THEN 1 ELSE 0 END + CASE WHEN product_id IS NOT NULL THEN 1 ELSE 0 END) = 1",
            name="ck_medication_identifier_exactly_one_target",
        ),
        sa.ForeignKeyConstraint(["ingredient_id"], ["medication_ingredients.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["concept_id"], ["medication_concepts.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["product_id"], ["medication_products.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["catalogue_version_id"], ["medication_catalogue_versions.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("terminology_system", "terminology_code", "catalogue_version_id", name="uq_medication_identifier_versioned_code"),
    )
    op.create_index("ix_medication_identifiers_ingredient", "medication_identifiers", ["ingredient_id"])
    op.create_index("ix_medication_identifiers_concept", "medication_identifiers", ["concept_id"])
    op.create_index("ix_medication_identifiers_product", "medication_identifiers", ["product_id"])


def downgrade() -> None:
    op.drop_index("ix_medication_identifiers_product", table_name="medication_identifiers")
    op.drop_index("ix_medication_identifiers_concept", table_name="medication_identifiers")
    op.drop_index("ix_medication_identifiers_ingredient", table_name="medication_identifiers")
    op.drop_table("medication_identifiers")
    _drop_check("medication_products", "ck_medication_products_status")
    op.drop_index("ix_medication_products_normalized_name", table_name="medication_products")
    _drop_fk("medication_products", "fk_med_products_catver")
    _drop_fk("medication_products", "fk_med_products_mfr")
    for column in ("product_status", "packaging_description", "catalogue_version_id", "manufacturer_id", "normalized_product_name"):
        op.drop_column("medication_products", column)
    op.drop_table("medication_manufacturers")
    _drop_check("medication_concept_ingredients", "ck_medication_concept_ingredients_active_role_consistent")
    _drop_check("medication_concept_ingredients", "ck_medication_concept_ingredients_role")
    for column in ("ingredient_role", "sort_order", "amount_unit", "amount_value"):
        op.drop_column("medication_concept_ingredients", column)
    _drop_check("medication_concepts", "ck_medication_concepts_positive_strength")
    _drop_check("medication_concepts", "ck_medication_concepts_type")
    op.drop_index("uq_medication_concepts_version_stable_key", table_name="medication_concepts")
    for column in ("is_active", "concept_type", "release_characteristic", "route_code", "dosage_form_code", "denominator_unit", "denominator_value", "concentration_unit", "concentration_value", "strength_unit", "strength_value", "normalized_name", "stable_key"):
        op.drop_column("medication_concepts", column)
    for column in ("is_active", "normalized_name"):
        op.drop_column("medication_ingredients", column)
    op.drop_index("uq_medication_catalogue_one_active_per_source", table_name="medication_catalogue_versions")
    _drop_check("medication_catalogue_versions", "ck_medication_catalogue_active_is_published")
    _drop_check("medication_catalogue_versions", "ck_medication_catalogue_versions_status")
    for column in ("metadata_json", "published_at", "imported_at", "status", "checksum_sha256", "license_name", "source_url", "source_release"):
        op.drop_column("medication_catalogue_versions", column)
