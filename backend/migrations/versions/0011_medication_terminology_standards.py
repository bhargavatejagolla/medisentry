"""Medication terminology standards, mapping provenance, and RLS policies.

Revision ID: 0011_terminology_standards
Revises: 0010_medication_catalogue
"""
from __future__ import annotations

import hashlib
from uuid import UUID

from alembic import op
import sqlalchemy as sa

from app.db.mixins import GUID

revision = "0011_terminology_standards"
down_revision = "0010_medication_catalogue"
branch_labels = None
depends_on = None

_SYSTEMS = (
    ("rxnorm", "RxNorm (NLM)", "http://www.nlm.nih.gov/research/umls/rxnorm", "multi", True,
     "Standardized clinical/branded drug & ingredient RxCUI (term types IN, SCD, SBD, GPCK, BPCK)."),
    ("unii", "FDA UNII", "http://fdasis.nlm.nih.gov", "ingredient", True,
     "FDA Unique Ingredient Identifier for active substances and moieties."),
    ("ndc", "FDA National Drug Code", "http://hl7.org/fhir/sid/ndc", "product", True,
     "US marketed drug product/package identifier (not interchangeable with RxCUI or ingredient)."),
    ("dailymed_spl_setid", "DailyMed SPL Set ID", "https://dailymed.nlm.nih.gov", "multi", True,
     "Structured Product Labeling document Set ID (identifies a label, not a single package)."),
    ("drugsetu_product_id", "DrugSetu Product ID", "https://drugsetu.com", "product", True,
     "DrugSetu Indian marketed product identifier (subject to API terms)."),
    ("az_india_csv_id", "A-Z Indian Medicine Dataset ID",
     "https://www.kaggle.com/datasets/shudhanshusingh/a-z-medicines-dataset-of-india", "product", True,
     "Original record ID from the local A-Z Medicine Dataset of India CSV."),
    ("medisentry_internal", "MediSentry Internal Identity", None, "multi", False,
     "Stable internal MediSentry UUID when no external terminology code exists."),
)


def _sys_id(code: str) -> str:
    digest = hashlib.sha256(f"medisentry:terminology_system:{code}".encode()).digest()[:16]
    return str(UUID(bytes=digest, version=4))


def upgrade() -> None:
    op.create_table(
        "terminology_systems",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("code", sa.String(64), nullable=False),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("canonical_uri", sa.String(255), nullable=True),
        sa.Column("version", sa.String(64), nullable=True),
        sa.Column("entity_scope", sa.String(24), server_default="multi", nullable=False),
        sa.Column("is_external", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code", name="uq_terminology_systems_code"),
        sa.CheckConstraint("entity_scope IN ('ingredient', 'concept', 'product', 'multi')", name="ck_terminology_systems_scope"),
    )

    sys_table = sa.table(
        "terminology_systems",
        sa.column("id", GUID()),
        sa.column("code", sa.String(64)),
        sa.column("name", sa.String(128)),
        sa.column("canonical_uri", sa.String(255)),
        sa.column("entity_scope", sa.String(24)),
        sa.column("is_external", sa.Boolean()),
        sa.column("description", sa.Text()),
    )
    op.bulk_insert(
        sys_table,
        [
            {
                "id": _sys_id(code),
                "code": code,
                "name": name,
                "canonical_uri": uri,
                "entity_scope": scope,
                "is_external": is_ext,
                "description": desc,
            }
            for code, name, uri, scope, is_ext, desc in _SYSTEMS
        ],
    )

    with op.batch_alter_table("medication_identifiers") as batch_op:
        batch_op.drop_constraint("uq_medication_identifier_versioned_code", type_="unique")
        batch_op.add_column(sa.Column("terminology_system_id", GUID(), nullable=True))
        batch_op.add_column(sa.Column("term_type", sa.String(32), nullable=True))
        batch_op.add_column(sa.Column("mapping_status", sa.String(24), server_default="provisional", nullable=False))
        batch_op.add_column(sa.Column("mapping_method", sa.String(64), server_default="source_import", nullable=False))
        batch_op.add_column(sa.Column("source_record_id", sa.String(128), nullable=True))
        batch_op.add_column(sa.Column("effective_date", sa.Date(), nullable=True))
        batch_op.add_column(sa.Column("reviewed_by", GUID(), nullable=True))
        batch_op.add_column(sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.create_foreign_key(
            "fk_medication_identifiers_system", "terminology_systems", ["terminology_system_id"], ["id"], ondelete="RESTRICT"
        )
        batch_op.create_foreign_key(
            "fk_medication_identifiers_reviewed_by", "profiles", ["reviewed_by"], ["id"], ondelete="SET NULL"
        )
        batch_op.create_check_constraint(
            "ck_medication_identifier_mapping_status",
            "mapping_status IN ('verified', 'provisional', 'conflicting', 'rejected', 'unmapped', 'unsupported')",
        )
    op.create_index("ix_medication_identifiers_sys_code", "medication_identifiers", ["terminology_system", "terminology_code"])

    op.create_table(
        "medication_terminology_evidence",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("identifier_id", GUID(), nullable=False),
        sa.Column("source_name", sa.String(128), nullable=False),
        sa.Column("source_record_id", sa.String(128), nullable=True),
        sa.Column("source_url", sa.String(512), nullable=True),
        sa.Column("source_version", sa.String(128), nullable=True),
        sa.Column("mapping_method", sa.String(64), nullable=False),
        sa.Column("verification_status", sa.String(24), server_default="provisional", nullable=False),
        sa.Column("raw_code", sa.String(128), nullable=True),
        sa.Column("raw_display", sa.String(255), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["identifier_id"], ["medication_identifiers.id"], ondelete="RESTRICT"),
        sa.CheckConstraint(
            "verification_status IN ('verified', 'provisional', 'conflicting', 'rejected')",
            name="ck_terminology_evidence_status",
        ),
    )
    op.create_index("ix_terminology_evidence_identifier", "medication_terminology_evidence", ["identifier_id"])

    if op.get_bind().dialect.name == "postgresql":
        for table in (
            "medication_manufacturers",
            "medication_identifiers",
            "terminology_systems",
            "medication_terminology_evidence",
        ):
            op.execute(f'ALTER TABLE public."{table}" ENABLE ROW LEVEL SECURITY')
            op.execute(f'ALTER TABLE public."{table}" FORCE ROW LEVEL SECURITY')
            op.execute(f'''CREATE POLICY {table}_read_catalogue ON public."{table}"
              FOR SELECT USING (public.medisentry_current_user_id() IS NOT NULL)''')


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        for table in (
            "medication_terminology_evidence",
            "terminology_systems",
            "medication_identifiers",
            "medication_manufacturers",
        ):
            op.execute(f'DROP POLICY IF EXISTS {table}_read_catalogue ON public."{table}"')
            if table in ("medication_manufacturers", "medication_identifiers"):
                op.execute(f'ALTER TABLE public."{table}" DISABLE ROW LEVEL SECURITY')

    op.drop_index("ix_terminology_evidence_identifier", table_name="medication_terminology_evidence")
    op.drop_table("medication_terminology_evidence")

    op.drop_index("ix_medication_identifiers_sys_code", table_name="medication_identifiers")
    with op.batch_alter_table("medication_identifiers") as batch_op:
        batch_op.drop_constraint("ck_medication_identifier_mapping_status", type_="check")
        batch_op.drop_constraint("fk_medication_identifiers_reviewed_by", type_="foreignkey")
        batch_op.drop_constraint("fk_medication_identifiers_system", type_="foreignkey")
        batch_op.drop_column("reviewed_at")
        batch_op.drop_column("reviewed_by")
        batch_op.drop_column("effective_date")
        batch_op.drop_column("source_record_id")
        batch_op.drop_column("mapping_method")
        batch_op.drop_column("mapping_status")
        batch_op.drop_column("term_type")
        batch_op.drop_column("terminology_system_id")
        batch_op.create_unique_constraint(
            "uq_medication_identifier_versioned_code",
            ["terminology_system", "terminology_code", "catalogue_version_id"],
        )

    op.drop_table("terminology_systems")
