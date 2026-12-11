"""Milestone 8 cross-platform analytics tables.

Revision ID: 0007_milestone8
Revises: 0006_milestone7
Create Date: 2026-12-11
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0007_milestone8"
down_revision: Union[str, Sequence[str], None] = "0006_milestone7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "metric_definitions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("platform", sa.String(length=32), nullable=False),
        sa.Column("metric_name", sa.String(length=80), nullable=False),
        sa.Column("definition_version", sa.String(length=24), nullable=False),
        sa.Column("unit", sa.String(length=32), nullable=False),
        sa.Column("description", sa.String(length=400), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("platform", "metric_name", "definition_version", name="uq_metric_def"),
    )

    op.create_table(
        "analytics_snapshots",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("channel_id", sa.Uuid(), nullable=False),
        sa.Column("content_job_id", sa.Uuid(), nullable=False),
        sa.Column("publishing_record_id", sa.Uuid(), nullable=False),
        sa.Column("metric_definition_id", sa.Uuid(), nullable=False),
        sa.Column("metric_value", sa.Float(), nullable=True),
        sa.Column("measurement_period", sa.String(length=16), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("data_status", sa.String(length=32), nullable=False),
        sa.Column("source_payload", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["channel_id"], ["channels.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["content_job_id"], ["content_jobs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["metric_definition_id"], ["metric_definitions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["publishing_record_id"], ["publishing_records.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_analytics_channel_observed", "analytics_snapshots", ["channel_id", "observed_at"], unique=False)
    op.create_index("ix_analytics_job_period", "analytics_snapshots", ["content_job_id", "measurement_period"], unique=False)

    op.create_table(
        "diagnosis_reports",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("channel_id", sa.Uuid(), nullable=False),
        sa.Column("content_job_id", sa.Uuid(), nullable=False),
        sa.Column("problem", sa.String(length=160), nullable=False),
        sa.Column("relevant_metrics", sa.JSON(), nullable=False),
        sa.Column("comparison_group_summary", sa.JSON(), nullable=False),
        sa.Column("comparability_level", sa.String(length=32), nullable=False),
        sa.Column("supporting_evidence", sa.JSON(), nullable=False),
        sa.Column("possible_explanations", sa.JSON(), nullable=False),
        sa.Column("alternative_explanations", sa.JSON(), nullable=False),
        sa.Column("confidence", sa.String(length=32), nullable=False),
        sa.Column("recommended_next_action", sa.String(length=400), nullable=False),
        sa.Column("experiment_required", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["channel_id"], ["channels.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["content_job_id"], ["content_jobs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_diagnosis_reports_content_job_id", "diagnosis_reports", ["content_job_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_diagnosis_reports_content_job_id", table_name="diagnosis_reports")
    op.drop_table("diagnosis_reports")
    op.drop_index("ix_analytics_job_period", table_name="analytics_snapshots")
    op.drop_index("ix_analytics_channel_observed", table_name="analytics_snapshots")
    op.drop_table("analytics_snapshots")
    op.drop_table("metric_definitions")
