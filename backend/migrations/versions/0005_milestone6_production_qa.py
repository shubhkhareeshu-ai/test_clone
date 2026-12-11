"""Milestone 6 media production, QA, and approvals tables.

Revision ID: 0005_milestone6
Revises: 0004_milestone5
Create Date: 2026-12-11
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0005_milestone6"
down_revision: Union[str, Sequence[str], None] = "0004_milestone5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "scene_plans",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("content_job_id", sa.Uuid(), nullable=False),
        sa.Column("script_version_id", sa.Uuid(), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("hybrid_budget_policy", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["content_job_id"], ["content_jobs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["script_version_id"], ["script_versions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_scene_plans_content_job_id", "scene_plans", ["content_job_id"], unique=False)

    op.create_table(
        "scenes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("scene_plan_id", sa.Uuid(), nullable=False),
        sa.Column("content_job_id", sa.Uuid(), nullable=False),
        sa.Column("scene_number", sa.Integer(), nullable=False),
        sa.Column("narration_text", sa.Text(), nullable=False),
        sa.Column("estimated_duration_sec", sa.Float(), nullable=False),
        sa.Column("visual_description", sa.Text(), nullable=False),
        sa.Column("media_type", sa.String(length=32), nullable=False),
        sa.Column("generation_prompt", sa.Text(), nullable=False),
        sa.Column("transition", sa.String(length=48), nullable=False),
        sa.Column("sound_requirement", sa.String(length=80), nullable=False),
        sa.Column("is_hook_or_climax", sa.Boolean(), nullable=False),
        sa.Column("selected_asset_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["content_job_id"], ["content_jobs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["scene_plan_id"], ["scene_plans.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_scenes_job_number", "scenes", ["content_job_id", "scene_number"], unique=False)

    op.create_table(
        "media_assets",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("content_job_id", sa.Uuid(), nullable=False),
        sa.Column("scene_id", sa.Uuid(), nullable=True),
        sa.Column("provider", sa.String(length=80), nullable=False),
        sa.Column("asset_type", sa.String(length=32), nullable=False),
        sa.Column("object_key", sa.String(length=512), nullable=False),
        sa.Column("mime_type", sa.String(length=80), nullable=False),
        sa.Column("checksum", sa.String(length=128), nullable=False),
        sa.Column("duration_sec", sa.Float(), nullable=False),
        sa.Column("licence_type", sa.String(length=120), nullable=False),
        sa.Column("rights_status", sa.String(length=32), nullable=False),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column("reusable", sa.Boolean(), nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["content_job_id"], ["content_jobs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["scene_id"], ["scenes.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_media_assets_job_type", "media_assets", ["content_job_id", "asset_type"], unique=False)

    op.create_table(
        "timeline_edl_versions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("content_job_id", sa.Uuid(), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("edl_blueprint", sa.JSON(), nullable=False),
        sa.Column("word_timestamps", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["content_job_id"], ["content_jobs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_timeline_edl_versions_content_job_id", "timeline_edl_versions", ["content_job_id"], unique=False)

    op.create_table(
        "render_jobs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("content_job_id", sa.Uuid(), nullable=False),
        sa.Column("timeline_edl_version_id", sa.Uuid(), nullable=False),
        sa.Column("render_version", sa.Integer(), nullable=False),
        sa.Column("output_asset_id", sa.Uuid(), nullable=True),
        sa.Column("output_profile", sa.String(length=32), nullable=False),
        sa.Column("processing_log", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["content_job_id"], ["content_jobs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["output_asset_id"], ["media_assets.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["timeline_edl_version_id"], ["timeline_edl_versions.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_render_jobs_content_job_id", "render_jobs", ["content_job_id"], unique=False)

    op.create_table(
        "publishing_packages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("content_job_id", sa.Uuid(), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("thumbnail_asset_id", sa.Uuid(), nullable=True),
        sa.Column("seo_title", sa.String(length=300), nullable=False),
        sa.Column("post_caption", sa.Text(), nullable=False),
        sa.Column("tags", sa.JSON(), nullable=False),
        sa.Column("hashtags", sa.JSON(), nullable=False),
        sa.Column("chapters", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["content_job_id"], ["content_jobs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["thumbnail_asset_id"], ["media_assets.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_publishing_packages_content_job_id", "publishing_packages", ["content_job_id"], unique=False)

    op.create_table(
        "qa_reports",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("content_job_id", sa.Uuid(), nullable=False),
        sa.Column("content_version_ref", sa.String(length=120), nullable=False),
        sa.Column("overall_status", sa.String(length=32), nullable=False),
        sa.Column("checks", sa.JSON(), nullable=False),
        sa.Column("blocking_failures", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["content_job_id"], ["content_jobs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_qa_reports_content_job_id", "qa_reports", ["content_job_id"], unique=False)

    op.create_table(
        "approvals",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("content_job_id", sa.Uuid(), nullable=False),
        sa.Column("content_version_ref", sa.String(length=120), nullable=False),
        sa.Column("approval_stage", sa.String(length=32), nullable=False),
        sa.Column("decision", sa.String(length=32), nullable=False),
        sa.Column("reviewer_user_id", sa.Uuid(), nullable=True),
        sa.Column("feedback_notes", sa.Text(), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["content_job_id"], ["content_jobs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reviewer_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_approvals_content_job_id", "approvals", ["content_job_id"], unique=False)
    op.create_index("ix_approvals_ws_decision", "approvals", ["workspace_id", "decision"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_approvals_ws_decision", table_name="approvals")
    op.drop_index("ix_approvals_content_job_id", table_name="approvals")
    op.drop_table("approvals")
    op.drop_index("ix_qa_reports_content_job_id", table_name="qa_reports")
    op.drop_table("qa_reports")
    op.drop_index("ix_publishing_packages_content_job_id", table_name="publishing_packages")
    op.drop_table("publishing_packages")
    op.drop_index("ix_render_jobs_content_job_id", table_name="render_jobs")
    op.drop_table("render_jobs")
    op.drop_index("ix_timeline_edl_versions_content_job_id", table_name="timeline_edl_versions")
    op.drop_table("timeline_edl_versions")
    op.drop_index("ix_media_assets_job_type", table_name="media_assets")
    op.drop_table("media_assets")
    op.drop_index("ix_scenes_job_number", table_name="scenes")
    op.drop_table("scenes")
    op.drop_index("ix_scene_plans_content_job_id", table_name="scene_plans")
    op.drop_table("scene_plans")
