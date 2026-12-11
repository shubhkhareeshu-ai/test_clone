"""Human approval records ORM model."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, ForeignKey, Index, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class Approval(Base):
    __tablename__ = "approvals"
    __table_args__ = (Index("ix_approvals_ws_decision", "workspace_id", "decision"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    content_job_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("content_jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    content_version_ref: Mapped[str] = mapped_column(String(120), nullable=False)
    approval_stage: Mapped[str] = mapped_column(String(32), nullable=False, default="final_video")
    decision: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING")
    reviewer_user_id: Mapped[UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    feedback_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
