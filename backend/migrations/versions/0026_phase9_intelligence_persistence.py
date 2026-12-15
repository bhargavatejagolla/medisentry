"""Phase 9.5-9.9: Persistent evidence, feedback governance, and model registry tables."""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.db.mixins import GUID

revision = "0026_phase9_intel_persist"
down_revision = "0025_phase8_review_events"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "evidence_sources",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("source_id", sa.String(128), nullable=False),
        sa.Column("version", sa.String(64), nullable=False),
        sa.Column("source_name", sa.String(255), nullable=False),
        sa.Column("publisher", sa.String(255), nullable=False),
        sa.Column("source_type", sa.String(64), nullable=False),
        sa.Column("jurisdiction", sa.String(64), server_default="India", nullable=False),
        sa.Column("applicable_population", sa.String(128), server_default="general", nullable=False),
        sa.Column("publication_date", sa.String(32), nullable=True),
        sa.Column("retrieval_date", sa.String(32), nullable=False),
        sa.Column("effective_from", sa.String(32), nullable=True),
        sa.Column("effective_until", sa.String(32), nullable=True),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("licence", sa.String(255), nullable=False),
        sa.Column("permitted_use", sa.String(128), server_default="clinical_decision_support_reference", nullable=False),
        sa.Column("redistribution_allowed", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("training_allowed", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("status", sa.String(32), server_default="pending_review", nullable=False),
        sa.Column("reviewer_id", sa.String(64), nullable=True),
        sa.Column("approved_at", sa.String(64), nullable=True),
        sa.Column("status_reason", sa.Text(), nullable=True),
        sa.Column("superseded_by", sa.String(128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("source_id", "version", name="uq_evidence_sources_source_ver"),
        sa.CheckConstraint(
            "status IN ('pending_review', 'approved', 'suspended', 'expired', 'rejected')",
            name="ck_evidence_sources_status",
        ),
    )

    op.create_table(
        "evidence_chunks",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("source_row_id", GUID(), nullable=False),
        sa.Column("chunk_id", sa.String(192), nullable=False),
        sa.Column("source_id", sa.String(128), nullable=False),
        sa.Column("source_name", sa.String(255), nullable=False),
        sa.Column("source_version", sa.String(64), nullable=False),
        sa.Column("section", sa.String(128), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=True),
        sa.Column("source_location", sa.String(255), nullable=False),
        sa.Column("passage", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("jurisdiction", sa.String(64), nullable=False),
        sa.Column("applicable_population", sa.String(128), nullable=False),
        sa.Column("evidence_type", sa.String(64), nullable=False),
        sa.Column("review_status", sa.String(32), nullable=False),
        sa.Column("effective_until", sa.String(32), nullable=True),
        sa.Column("limitations", sa.Text(), nullable=True),
        sa.Column("medication_terms_json", sa.Text(), server_default="[]", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("chunk_id"),
        sa.ForeignKeyConstraint(["source_row_id"], ["evidence_sources.id"], ondelete="RESTRICT"),
    )
    op.create_index("ix_evidence_chunks_source_row", "evidence_chunks", ["source_row_id"])
    op.create_index("ix_evidence_chunks_status_jur", "evidence_chunks", ["review_status", "jurisdiction"])

    op.create_table(
        "intelligence_feedback_events",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("organization_id", GUID(), nullable=False),
        sa.Column("review_event_id", sa.String(128), nullable=False),
        sa.Column("prediction_id", sa.String(128), nullable=False),
        sa.Column("candidate_id", sa.String(128), nullable=True),
        sa.Column("reviewer_id", sa.String(64), nullable=False),
        sa.Column("decision", sa.String(32), nullable=False),
        sa.Column("query_text", sa.Text(), nullable=False),
        sa.Column("candidate_text", sa.Text(), nullable=True),
        sa.Column("corrected_identity", sa.Text(), nullable=True),
        sa.Column("reason_code", sa.String(64), nullable=False),
        sa.Column("evidence_refs_json", sa.Text(), server_default="[]", nullable=False),
        sa.Column("model_version", sa.String(64), nullable=False),
        sa.Column("catalogue_version", sa.String(64), nullable=False),
        sa.Column("reviewed_at", sa.String(64), nullable=False),
        sa.Column("approval_status", sa.String(32), server_default="pending", nullable=False),
        sa.Column("validation_issues_json", sa.Text(), server_default="[]", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="RESTRICT"),
        sa.CheckConstraint("decision IN ('confirmed', 'rejected', 'ambiguous', 'corrected')", name="ck_intel_feedback_decision"),
        sa.CheckConstraint("approval_status IN ('pending', 'approved', 'rejected', 'disputed')", name="ck_intel_feedback_approval"),
    )
    op.create_index("ix_intel_feedback_org_status", "intelligence_feedback_events", ["organization_id", "approval_status"])

    op.create_table(
        "intelligence_feedback_audits",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("feedback_id", GUID(), nullable=False),
        sa.Column("organization_id", GUID(), nullable=False),
        sa.Column("reviewer_id", sa.String(64), nullable=False),
        sa.Column("decision", sa.String(32), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["feedback_id"], ["intelligence_feedback_events.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="RESTRICT"),
    )
    op.create_index("ix_intel_feedback_audits_fb", "intelligence_feedback_audits", ["feedback_id", "created_at"])

    op.create_table(
        "intelligence_model_registry",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("model_id", sa.String(128), nullable=False),
        sa.Column("version", sa.String(64), nullable=False),
        sa.Column("algorithm", sa.String(64), nullable=False),
        sa.Column("dataset_version", sa.String(64), nullable=False),
        sa.Column("feature_version", sa.String(64), nullable=False),
        sa.Column("catalogue_version", sa.String(64), nullable=True),
        sa.Column("training_code_revision", sa.String(64), nullable=False),
        sa.Column("calibration_method", sa.String(64), nullable=False),
        sa.Column("artifact_filename", sa.String(255), nullable=False),
        sa.Column("artifact_sha256", sa.String(64), nullable=False),
        sa.Column("artifact_signature", sa.String(64), nullable=False),
        sa.Column("evaluation_metrics_json", sa.Text(), server_default="{}", nullable=False),
        sa.Column("status", sa.String(32), server_default="trained", nullable=False),
        sa.Column("approver_id", sa.String(64), nullable=True),
        sa.Column("approved_at", sa.String(64), nullable=True),
        sa.Column("rollback_target", sa.String(192), nullable=True),
        sa.Column("limitations_json", sa.Text(), server_default="[]", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("model_id", "version", name="uq_intel_model_registry_id_ver"),
        sa.CheckConstraint(
            "status IN ('draft', 'trained', 'evaluated', 'pending_approval', 'approved', 'deployed', 'deprecated', 'rejected')",
            name="ck_intel_model_registry_status",
        ),
    )

    op.create_table(
        "intelligence_model_audits",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("model_row_id", GUID(), nullable=False),
        sa.Column("actor_id", sa.String(64), nullable=False),
        sa.Column("action", sa.String(32), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["model_row_id"], ["intelligence_model_registry.id"], ondelete="RESTRICT"),
    )
    op.create_index("ix_intel_model_audits_model", "intelligence_model_audits", ["model_row_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_intel_model_audits_model", table_name="intelligence_model_audits")
    op.drop_table("intelligence_model_audits")
    op.drop_table("intelligence_model_registry")
    op.drop_index("ix_intel_feedback_audits_fb", table_name="intelligence_feedback_audits")
    op.drop_table("intelligence_feedback_audits")
    op.drop_index("ix_intel_feedback_org_status", table_name="intelligence_feedback_events")
    op.drop_table("intelligence_feedback_events")
    op.drop_index("ix_evidence_chunks_status_jur", table_name="evidence_chunks")
    op.drop_index("ix_evidence_chunks_source_row", table_name="evidence_chunks")
    op.drop_table("evidence_chunks")
    op.drop_table("evidence_sources")
