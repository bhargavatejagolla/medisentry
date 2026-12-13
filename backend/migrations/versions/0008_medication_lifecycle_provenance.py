"""add medication lifecycle and provenance fields

Revision ID: 0008_medication_lifecycle
Revises: 0007_clinical_context_history
"""
from alembic import op
import sqlalchemy as sa
from app.db.mixins import GUID

revision = "0008_medication_lifecycle"
down_revision = "0007_clinical_context_history"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("patient_medications") as batch:
        batch.add_column(sa.Column("medication_kind", sa.String(length=32), nullable=False, server_default="reported"))
        batch.add_column(sa.Column("start_date", sa.Date(), nullable=True))
        batch.add_column(sa.Column("end_date", sa.Date(), nullable=True))
        batch.add_column(sa.Column("effective_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("prescribed_by", GUID(), nullable=True))
        batch.add_column(sa.Column("recorded_by", GUID(), nullable=True))
        batch.add_column(sa.Column("verification_status", sa.String(length=32), nullable=False, server_default="unknown"))
        batch.add_column(sa.Column("discontinued_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("discontinuation_reason", sa.Text(), nullable=True))
        batch.create_foreign_key("fk_patient_medications_prescribed_by_profiles", "profiles", ["prescribed_by"], ["id"], ondelete="SET NULL")
        batch.create_foreign_key("fk_patient_medications_recorded_by_profiles", "profiles", ["recorded_by"], ["id"], ondelete="SET NULL")
        batch.create_check_constraint("ck_patient_meds_status", "status IN ('active', 'discontinued', 'on_hold', 'unknown', 'historical')")
        batch.create_check_constraint("ck_patient_meds_kind", "medication_kind IN ('prescribed', 'reported', 'administered', 'unknown')")
        batch.create_check_constraint("ck_patient_meds_verification", "verification_status IN ('unknown', 'unconfirmed', 'verified', 'rejected')")
    op.create_index("ix_patient_meds_patient_dates", "patient_medications", ["patient_id", "start_date", "end_date"])


def downgrade() -> None:
    op.drop_index("ix_patient_meds_patient_dates", table_name="patient_medications")
    with op.batch_alter_table("patient_medications") as batch:
        batch.drop_constraint("ck_patient_meds_verification", type_="check")
        batch.drop_constraint("ck_patient_meds_kind", type_="check")
        batch.drop_constraint("ck_patient_meds_status", type_="check")
        batch.drop_constraint("fk_patient_medications_recorded_by_profiles", type_="foreignkey")
        batch.drop_constraint("fk_patient_medications_prescribed_by_profiles", type_="foreignkey")
        for column in ("discontinuation_reason", "discontinued_at", "verification_status", "recorded_by", "prescribed_by", "effective_at", "end_date", "start_date", "medication_kind"):
            batch.drop_column(column)
