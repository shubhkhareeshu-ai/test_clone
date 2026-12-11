"""Versioned channel strategy ORM model."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class StrategyVersion(Base):
    __tablename__ = "strategy_versions"
    __table_args__ = (
        UniqueConstraint("channel_id", "version_number", name="uq_strategy_channel_version"),
        Index("ix_strategy_channel_status", "channel_id", "approval_status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    channel_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("channels.id", ondelete="CASCADE"), nullable=False
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    strategy: Mapped[dict[str, Any]] = mapped_column(default=dict, nullable=False)
    origin_learning_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    change_reason: Mapped[str] = mapped_column(
        String(400), nullable=False, default="Initial channel strategy"
    )
    approval_status: Mapped[str] = mapped_column(String(32), nullable=False, default="ACTIVE")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
