"""Publishing records ORM model."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class PublishingRecord(Base):
    __tablename__ = "publishing_records"
    __table_args__ = (
        Index("ix_publishing_job_platform", "content_job_id", "platform"),
        Index("ix_publishing_ws_status", "workspace_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    content_job_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("content_jobs.id", ondelete="CASCADE"), nullable=False
    )
    connected_account_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("connected_accounts.id", ondelete="CASCADE"), nullable=False
    )
    approval_id: Mapped[UUID | None] = mapped_column(
        Uuid, ForeignKey("approvals.id", ondelete="SET NULL"), nullable=True
    )
    content_version_ref: Mapped[str] = mapped_column(String(120), nullable=False)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)  # youtube | instagram
    idempotency_key: Mapped[str] = mapped_column(String(200), unique=True, nullable=False)
    platform_content_id: Mapped[str | None] = mapped_column(String(160), nullable=True)
    external_upload_session_id: Mapped[str | None] = mapped_column(String(512), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING")
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    permalink: Mapped[str] = mapped_column(String(1024), nullable=False, default="")
    quota_units_charged: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
