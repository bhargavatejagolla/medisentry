"""complete medication reconciliation workflow

Revision ID: 0009_reconciliation_workflow
Revises: 0008_medication_lifecycle
"""
from alembic import op
import sqlalchemy as sa
from app.db.mixins import GUID

revision = "0009_reconciliation_workflow"
down_revision = "0008_medication_lifecycle"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("medication_reconciliation_sessions") as batch:
        batch.add_column(sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))
        batch.add_column(sa.Column("source_label", sa.String(255), nullable=True))
        batch.add_column(sa.Column("reconciliation_notes", sa.Text(), nullable=True))
    with op.batch_alter_table("medication_reconciliation_items") as batch:
        batch.add_column(sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))
        batch.add_column(sa.Column("strength", sa.String(64), nullable=True))
        batch.add_column(sa.Column("dose", sa.String(64), nullable=True))
        batch.add_column(sa.Column("route", sa.String(64), nullable=True))
        batch.add_column(sa.Column("frequency", sa.String(64), nullable=True))
        batch.add_column(sa.Column("reported_status", sa.String(32), nullable=False, server_default="unknown"))
        batch.add_column(sa.Column("medication_kind", sa.String(32), nullable=False, server_default="reported"))
        batch.add_column(sa.Column("source_type", sa.String(64), nullable=False, server_default="patient_report"))
        batch.add_column(sa.Column("source_label", sa.String(255), nullable=True))
        batch.add_column(sa.Column("prescribed_by", GUID(), nullable=True))
        batch.add_column(sa.Column("start_date", sa.Date(), nullable=True))
        batch.add_column(sa.Column("end_date", sa.Date(), nullable=True))
        batch.add_column(sa.Column("effective_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("duplicate_of_item_id", GUID(), nullable=True))
        batch.add_column(sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True))
        batch.create_foreign_key("fk_recon_item_duplicate_of", "medication_reconciliation_items", ["duplicate_of_item_id"], ["id"], ondelete="SET NULL")
        batch.create_foreign_key("fk_recon_item_prescribed_by_profiles", "profiles", ["prescribed_by"], ["id"], ondelete="SET NULL")
        batch.create_check_constraint("ck_recon_item_reported_status", "reported_status IN ('active', 'discontinued', 'on_hold', 'unknown', 'historical')")
        batch.create_check_constraint("ck_recon_item_medication_kind", "medication_kind IN ('prescribed', 'reported', 'administered', 'unknown')")
    op.create_index("ix_recon_sessions_patient_status", "medication_reconciliation_sessions", ["patient_id", "status", "created_at"])
    op.create_index("ix_recon_items_session_decision", "medication_reconciliation_items", ["session_id", "decision"])


def downgrade() -> None:
    op.drop_index("ix_recon_items_session_decision", table_name="medication_reconciliation_items")
    op.drop_index("ix_recon_sessions_patient_status", table_name="medication_reconciliation_sessions")
    with op.batch_alter_table("medication_reconciliation_items") as batch:
        batch.drop_constraint("ck_recon_item_medication_kind", type_="check")
        batch.drop_constraint("ck_recon_item_reported_status", type_="check")
        batch.drop_constraint("fk_recon_item_prescribed_by_profiles", type_="foreignkey")
        batch.drop_constraint("fk_recon_item_duplicate_of", type_="foreignkey")
        for name in ("reviewed_at", "duplicate_of_item_id", "effective_at", "end_date", "start_date", "prescribed_by", "source_label", "source_type", "medication_kind", "reported_status", "frequency", "route", "dose", "strength", "updated_at"):
            batch.drop_column(name)
    with op.batch_alter_table("medication_reconciliation_sessions") as batch:
        for name in ("reconciliation_notes", "source_label", "updated_at"):
            batch.drop_column(name)
