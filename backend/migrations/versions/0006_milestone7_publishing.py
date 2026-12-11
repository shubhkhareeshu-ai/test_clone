"""Milestone 7 publishing records table.

Revision ID: 0006_milestone7
Revises: 0005_milestone6
Create Date: 2026-12-11
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0006_milestone7"
down_revision: Union[str, Sequence[str], None] = "0005_milestone6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "publishing_records",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("content_job_id", sa.Uuid(), nullable=False),
        sa.Column("connected_account_id", sa.Uuid(), nullable=False),
        sa.Column("approval_id", sa.Uuid(), nullable=True),
        sa.Column("content_version_ref", sa.String(length=120), nullable=False),
        sa.Column("platform", sa.String(length=32), nullable=False),
        sa.Column("idempotency_key", sa.String(length=200), nullable=False),
        sa.Column("platform_content_id", sa.String(length=160), nullable=True),
        sa.Column("external_upload_session_id", sa.String(length=512), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("permalink", sa.String(length=1024), nullable=False),
        sa.Column("quota_units_charged", sa.Integer(), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["approval_id"], ["approvals.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["connected_account_id"], ["connected_accounts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["content_job_id"], ["content_jobs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("idempotency_key"),
    )
    op.create_index("ix_publishing_job_platform", "publishing_records", ["content_job_id", "platform"], unique=False)
    op.create_index("ix_publishing_ws_status", "publishing_records", ["workspace_id", "status"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_publishing_ws_status", table_name="publishing_records")
    op.drop_index("ix_publishing_job_platform", table_name="publishing_records")
    op.drop_table("publishing_records")
