"""enrich clinical context and encounter history

Revision ID: 0007_clinical_context_history
Revises: 0006_patient_identity
"""
from alembic import op
import sqlalchemy as sa
from app.db.mixins import GUID

revision = "0007_clinical_context_history"
down_revision = "0006_patient_identity"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("patients") as batch:
        batch.add_column(sa.Column("pregnancy_status", sa.String(length=32), nullable=False, server_default="unknown"))
        batch.create_check_constraint("ck_patients_pregnancy_status", "pregnancy_status IN ('unknown', 'pregnant', 'not_pregnant', 'not_applicable')")
    with op.batch_alter_table("patient_conditions") as batch:
        batch.add_column(sa.Column("encounter_id", GUID(), nullable=True))
        batch.create_foreign_key("fk_patient_conditions_encounter", "patient_encounters", ["encounter_id"], ["id"], ondelete="SET NULL")
        batch.add_column(sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("notes", sa.Text(), nullable=True))
    with op.batch_alter_table("patient_allergies") as batch:
        batch.add_column(sa.Column("encounter_id", GUID(), nullable=True))
        batch.create_foreign_key("fk_patient_allergies_encounter", "patient_encounters", ["encounter_id"], ["id"], ondelete="SET NULL")
        batch.add_column(sa.Column("onset_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("notes", sa.Text(), nullable=True))
    with op.batch_alter_table("clinical_observations") as batch:
        batch.add_column(sa.Column("encounter_id", GUID(), nullable=True))
        batch.create_foreign_key("fk_clinical_observations_encounter", "patient_encounters", ["encounter_id"], ["id"], ondelete="SET NULL")
        batch.add_column(sa.Column("interpretation", sa.String(length=64), nullable=True))
        batch.add_column(sa.Column("verification_status", sa.String(length=32), nullable=False, server_default="unconfirmed"))
        batch.add_column(sa.Column("notes", sa.Text(), nullable=True))
    with op.batch_alter_table("patient_encounters") as batch:
        batch.add_column(sa.Column("encounter_status", sa.String(length=32), nullable=False, server_default="completed"))
        batch.add_column(sa.Column("reason", sa.Text(), nullable=True))
        batch.add_column(sa.Column("summary", sa.Text(), nullable=True))
        batch.add_column(sa.Column("recorded_by", GUID(), nullable=True))
        batch.add_column(sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))
        batch.create_foreign_key("fk_patient_encounters_recorded_by_profiles", "profiles", ["recorded_by"], ["id"], ondelete="SET NULL")
        batch.create_check_constraint("ck_patient_encounters_status", "encounter_status IN ('planned', 'in_progress', 'completed', 'cancelled')")
    op.create_index("ix_patient_encounters_patient_started", "patient_encounters", ["patient_id", "started_at"])


def downgrade() -> None:
    with op.batch_alter_table("patients") as batch:
        batch.drop_constraint("ck_patients_pregnancy_status", type_="check")
        batch.drop_column("pregnancy_status")
    op.drop_index("ix_patient_encounters_patient_started", table_name="patient_encounters")
    with op.batch_alter_table("patient_encounters") as batch:
        batch.drop_constraint("ck_patient_encounters_status", type_="check")
        batch.drop_constraint("fk_patient_encounters_recorded_by_profiles", type_="foreignkey")
        for col in ("recorded_at", "recorded_by", "summary", "reason", "encounter_status"):
            batch.drop_column(col)
    with op.batch_alter_table("clinical_observations") as batch:
        batch.add_column(sa.Column("encounter_id", GUID(), nullable=True))
        batch.create_foreign_key("fk_clinical_observations_encounter", "patient_encounters", ["encounter_id"], ["id"], ondelete="SET NULL")
        for col in ("notes", "verification_status", "interpretation"):
            batch.drop_column(col)
    with op.batch_alter_table("patient_allergies") as batch:
        batch.add_column(sa.Column("encounter_id", GUID(), nullable=True))
        batch.create_foreign_key("fk_patient_allergies_encounter", "patient_encounters", ["encounter_id"], ["id"], ondelete="SET NULL")
        batch.drop_column("notes")
        batch.drop_column("onset_at")
    with op.batch_alter_table("patient_conditions") as batch:
        batch.add_column(sa.Column("encounter_id", GUID(), nullable=True))
        batch.create_foreign_key("fk_patient_conditions_encounter", "patient_encounters", ["encounter_id"], ["id"], ondelete="SET NULL")
        batch.drop_column("notes")
        batch.drop_column("resolved_at")
