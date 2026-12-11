"""Content opportunities ORM model."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class ContentOpportunity(Base):
    __tablename__ = "content_opportunities"
    __table_args__ = (Index("ix_opportunities_channel_status", "channel_id", "status"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    channel_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("channels.id", ondelete="CASCADE"), nullable=False
    )
    topic: Mapped[str] = mapped_column(String(300), nullable=False)
    category: Mapped[str] = mapped_column(
        String(48), nullable=False
    )  # emerging_trend | evergreen | seasonal | ...
    recommended_format: Mapped[str] = mapped_column(String(32), nullable=False, default="longform_5m")
    opportunity_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    score_breakdown: Mapped[dict[str, Any]] = mapped_column(default=dict, nullable=False)
    evidence: Mapped[list[Any]] = mapped_column(default=list, nullable=False)
    eligibility_blocked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    risk_notes: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="PROPOSED")
    rejection_reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
