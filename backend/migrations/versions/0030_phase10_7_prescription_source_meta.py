"""Phase 10.7: Multi-doctor prescription provenance metadata on patient_documents.

Revision ID: 0030_phase10_7_doc_metadata
Revises: 0029_phase10_6_patient_links
Create Date: 2026-12-16
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0030_phase10_7_doc_metadata"
down_revision = "0029_phase10_6_patient_links"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("patient_documents", sa.Column("prescriber_name", sa.String(length=200), nullable=True))
    op.add_column("patient_documents", sa.Column("prescriber_specialty", sa.String(length=120), nullable=True))
    op.add_column("patient_documents", sa.Column("facility_name", sa.String(length=200), nullable=True))
    op.add_column("patient_documents", sa.Column("prescription_date", sa.String(length=32), nullable=True))


def downgrade() -> None:
    op.drop_column("patient_documents", "prescription_date")
    op.drop_column("patient_documents", "facility_name")
    op.drop_column("patient_documents", "prescriber_specialty")
    op.drop_column("patient_documents", "prescriber_name")
