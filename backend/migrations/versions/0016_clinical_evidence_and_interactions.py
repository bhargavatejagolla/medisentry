"""Phase 5.1-5.2 governed clinical sources, evidence registry, rules, and interaction tables.

Revision ID: 0016_clinical_evidence_ddi
Revises: 0015_identity_reviews
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.db.mixins import GUID

revision = "0016_clinical_evidence_ddi"
down_revision = "0015_identity_reviews"
branch_labels = None
depends_on = None

_NEW_TABLES = (
    "clinical_sources",
    "clinical_evidence_registry",
    "clinical_rules",
    "clinical_rule_evidence",
    "drug_interaction_rules",
)


def upgrade() -> None:
    op.create_table(
        "clinical_sources",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("source_code", sa.String(64), nullable=False),
        sa.Column("organization", sa.String(128), nullable=False),
        sa.Column("source_name", sa.String(255), nullable=False),
        sa.Column("source_type", sa.String(64), nullable=False),
        sa.Column("source_url", sa.String(512), nullable=True),
        sa.Column("publication_version", sa.String(64), nullable=True),
        sa.Column("license_name", sa.String(128), nullable=True),
        sa.Column("permitted_use", sa.Text(), nullable=True),
        sa.Column("review_status", sa.String(24), server_default="draft", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("source_code", name="uq_clinical_sources_code"),
        sa.CheckConstraint(
            "review_status IN ('draft', 'reviewed', 'approved', 'retired')",
            name="ck_clinical_sources_status",
        ),
    )

    op.create_table(
        "clinical_evidence_registry",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("evidence_code", sa.String(64), nullable=False),
        sa.Column("source_id", GUID(), nullable=False),
        sa.Column("locator", sa.String(255), nullable=True),
        sa.Column("summary_text", sa.Text(), nullable=False),
        sa.Column("evidence_quality", sa.String(32), server_default="moderate", nullable=False),
        sa.Column("applicable_concepts_json", sa.Text(), server_default="[]", nullable=False),
        sa.Column("limitations", sa.Text(), server_default="", nullable=False),
        sa.Column("effective_date", sa.Date(), nullable=True),
        sa.Column("expires_at", sa.Date(), nullable=True),
        sa.Column("review_status", sa.String(24), server_default="draft", nullable=False),
        sa.Column("reviewed_by", GUID(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["source_id"], ["clinical_sources.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["reviewed_by"], ["profiles.id"], ondelete="SET NULL"),
        sa.UniqueConstraint("evidence_code", name="uq_clinical_evidence_registry_code"),
        sa.CheckConstraint(
            "review_status IN ('draft', 'reviewed', 'approved', 'retired')",
            name="ck_clinical_evidence_registry_status",
        ),
        sa.CheckConstraint(
            "evidence_quality IN ('high', 'moderate', 'low', 'expert_consensus')",
            name="ck_clinical_evidence_registry_quality",
        ),
    )
    op.create_index("ix_clinical_evidence_registry_source", "clinical_evidence_registry", ["source_id"])

    op.create_table(
        "clinical_rules",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("rule_code", sa.String(64), nullable=False),
        sa.Column("version", sa.String(32), server_default="1.0.0", nullable=False),
        sa.Column("rule_type", sa.String(32), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("description", sa.Text(), server_default="", nullable=False),
        sa.Column("severity", sa.String(32), nullable=False),
        sa.Column("clinical_significance", sa.String(64), server_default="moderate", nullable=False),
        sa.Column("suggested_action", sa.Text(), nullable=False),
        sa.Column("status", sa.String(24), server_default="draft", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("rule_code", "version", name="uq_clinical_rules_code_version"),
        sa.CheckConstraint(
            "rule_type IN ('interaction', 'duplicate_therapy', 'renal_dose', 'contraindication')",
            name="ck_clinical_rules_type",
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'approved', 'retired')",
            name="ck_clinical_rules_status",
        ),
    )

    op.create_table(
        "clinical_rule_evidence",
        sa.Column("rule_id", GUID(), nullable=False),
        sa.Column("evidence_id", GUID(), nullable=False),
        sa.PrimaryKeyConstraint("rule_id", "evidence_id"),
        sa.ForeignKeyConstraint(["rule_id"], ["clinical_rules.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["evidence_id"], ["clinical_evidence_registry.id"], ondelete="RESTRICT"),
    )

    op.create_table(
        "drug_interaction_rules",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("rule_id", GUID(), nullable=False),
        sa.Column("ingredient_a_key", sa.String(128), nullable=False),
        sa.Column("ingredient_b_key", sa.String(128), nullable=False),
        sa.Column("additional_ingredients_json", sa.Text(), server_default="[]", nullable=False),
        sa.Column("severity", sa.String(32), nullable=False),
        sa.Column("clinical_significance", sa.String(64), nullable=False),
        sa.Column("mechanism", sa.Text(), nullable=True),
        sa.Column("suggested_action", sa.Text(), nullable=False),
        sa.Column("limitations", sa.Text(), server_default="", nullable=False),
        sa.Column("evidence_status", sa.String(24), server_default="draft", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["rule_id"], ["clinical_rules.id"], ondelete="RESTRICT"),
        sa.CheckConstraint(
            "evidence_status IN ('approved', 'draft', 'conflicting', 'retired')",
            name="ck_drug_interaction_rules_status",
        ),
    )
    op.create_index("ix_drug_interaction_rules_pair", "drug_interaction_rules", ["ingredient_a_key", "ingredient_b_key"])

    if op.get_bind().dialect.name == "postgresql":
        for table in _NEW_TABLES:
            op.execute(f'ALTER TABLE public."{table}" ENABLE ROW LEVEL SECURITY')
            op.execute(f'ALTER TABLE public."{table}" FORCE ROW LEVEL SECURITY')
            op.execute(
                f'CREATE POLICY {table}_read_clinical ON public."{table}" '
                f'FOR SELECT USING (public.medisentry_current_user_id() IS NOT NULL)'
            )


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        for table in reversed(_NEW_TABLES):
            op.execute(f'DROP POLICY IF EXISTS {table}_read_clinical ON public."{table}"')
            op.execute(f'ALTER TABLE public."{table}" DISABLE ROW LEVEL SECURITY')

    op.drop_index("ix_drug_interaction_rules_pair", table_name="drug_interaction_rules")
    op.drop_table("drug_interaction_rules")
    op.drop_table("clinical_rule_evidence")
    op.drop_table("clinical_rules")
    op.drop_index("ix_clinical_evidence_registry_source", table_name="clinical_evidence_registry")
    op.drop_table("clinical_evidence_registry")
    op.drop_table("clinical_sources")
