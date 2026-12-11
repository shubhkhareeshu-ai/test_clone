"""Milestone 5 research, opportunity, strategy, and content tables.

Revision ID: 0004_milestone5
Revises: 0003_milestone4
Create Date: 2026-12-11
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0004_milestone5"
down_revision: Union[str, Sequence[str], None] = "0003_milestone4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "content_opportunities",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("channel_id", sa.Uuid(), nullable=False),
        sa.Column("topic", sa.String(length=300), nullable=False),
        sa.Column("category", sa.String(length=48), nullable=False),
        sa.Column("recommended_format", sa.String(length=32), nullable=False),
        sa.Column("opportunity_score", sa.Float(), nullable=False),
        sa.Column("score_breakdown", sa.JSON(), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("eligibility_blocked", sa.Boolean(), nullable=False),
        sa.Column("risk_notes", sa.String(length=500), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("rejection_reason", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["channel_id"], ["channels.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_opportunities_channel_status", "content_opportunities", ["channel_id", "status"], unique=False)

    op.create_table(
        "strategy_versions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("channel_id", sa.Uuid(), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("strategy", sa.JSON(), nullable=False),
        sa.Column("origin_learning_id", sa.Uuid(), nullable=True),
        sa.Column("change_reason", sa.String(length=400), nullable=False),
        sa.Column("approval_status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["channel_id"], ["channels.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("channel_id", "version_number", name="uq_strategy_channel_version"),
    )
    op.create_index("ix_strategy_channel_status", "strategy_versions", ["channel_id", "approval_status"], unique=False)

    op.create_table(
        "storytelling_techniques",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("pattern_type", sa.String(length=64), nullable=False),
        sa.Column("structure_template", sa.JSON(), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )

    op.create_table(
        "content_jobs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("channel_id", sa.Uuid(), nullable=False),
        sa.Column("opportunity_id", sa.Uuid(), nullable=True),
        sa.Column("parent_job_id", sa.Uuid(), nullable=True),
        sa.Column("brand_dna_version_id", sa.Uuid(), nullable=False),
        sa.Column("strategy_version_id", sa.Uuid(), nullable=False),
        sa.Column("stream_type", sa.String(length=32), nullable=False),
        sa.Column("input_mode", sa.String(length=32), nullable=False),
        sa.Column("user_concept_prompt", sa.Text(), nullable=True),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("format", sa.String(length=16), nullable=False),
        sa.Column("target_duration_sec", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["brand_dna_version_id"], ["brand_dna_versions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["channel_id"], ["channels.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["opportunity_id"], ["content_opportunities.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["parent_job_id"], ["content_jobs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["strategy_version_id"], ["strategy_versions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_content_jobs_channel_status", "content_jobs", ["channel_id", "status"], unique=False)

    op.create_table(
        "research_dossiers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("content_job_id", sa.Uuid(), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("research_question", sa.String(length=400), nullable=False),
        sa.Column("topic_background", sa.Text(), nullable=False),
        sa.Column("research_summary", sa.Text(), nullable=False),
        sa.Column("timeline", sa.JSON(), nullable=False),
        sa.Column("knowledge_gaps", sa.JSON(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("requires_human_review", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["content_job_id"], ["content_jobs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_research_dossiers_content_job_id", "research_dossiers", ["content_job_id"], unique=False)

    op.create_table(
        "research_claims",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("research_dossier_id", sa.Uuid(), nullable=False),
        sa.Column("claim_text", sa.Text(), nullable=False),
        sa.Column("claim_type", sa.String(length=32), nullable=False),
        sa.Column("verification_status", sa.String(length=32), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["research_dossier_id"], ["research_dossiers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "research_sources",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("research_claim_id", sa.Uuid(), nullable=False),
        sa.Column("source_url", sa.String(length=1024), nullable=False),
        sa.Column("source_title", sa.String(length=400), nullable=False),
        sa.Column("source_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("accessed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("evidence_note", sa.String(length=500), nullable=False),
        sa.ForeignKeyConstraint(["research_claim_id"], ["research_claims.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "script_versions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("content_job_id", sa.Uuid(), nullable=False),
        sa.Column("research_dossier_id", sa.Uuid(), nullable=True),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("storytelling_pattern", sa.String(length=64), nullable=False),
        sa.Column("hook", sa.Text(), nullable=False),
        sa.Column("alternative_hooks", sa.JSON(), nullable=False),
        sa.Column("script_content", sa.JSON(), nullable=False),
        sa.Column("claim_refs", sa.JSON(), nullable=False),
        sa.Column("originality_score", sa.Float(), nullable=False),
        sa.Column("originality_passed", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["content_job_id"], ["content_jobs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["research_dossier_id"], ["research_dossiers.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_script_versions_content_job_id", "script_versions", ["content_job_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_script_versions_content_job_id", table_name="script_versions")
    op.drop_table("script_versions")
    op.drop_table("research_sources")
    op.drop_table("research_claims")
    op.drop_index("ix_research_dossiers_content_job_id", table_name="research_dossiers")
    op.drop_table("research_dossiers")
    op.drop_index("ix_content_jobs_channel_status", table_name="content_jobs")
    op.drop_table("content_jobs")
    op.drop_table("storytelling_techniques")
    op.drop_index("ix_strategy_channel_status", table_name="strategy_versions")
    op.drop_table("strategy_versions")
    op.drop_index("ix_opportunities_channel_status", table_name="content_opportunities")
    op.drop_table("content_opportunities")
