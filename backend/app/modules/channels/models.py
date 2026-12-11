"""Channel and connected social account ORM models."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer, LargeBinary, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


def default_approval_policies() -> dict[str, str]:
    return {
        "longform_5m": "approval_required",
        "derived_short": "autopilot",
        "standalone_short": "autopilot",
    }


def default_schedule_config() -> dict[str, Any]:
    return {
        "timezone": "Asia/Kolkata",
        "longform_per_week": 2,
        "standalone_shorts_per_day": 1,
        "auto_repurpose_derived_shorts": True,
        "derived_shorts_count": 3,
    }


class Channel(Base):
    __tablename__ = "channels"
    __table_args__ = (Index("ix_channels_workspace_status", "workspace_id", "status"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    primary_platform_group: Mapped[str] = mapped_column(
        String(64), nullable=False, default="youtube_instagram"
    )
    current_genre: Mapped[str] = mapped_column(String(160), nullable=False)
    approval_policies: Mapped[dict[str, Any]] = mapped_column(
        default=default_approval_policies, nullable=False
    )
    schedule_config: Mapped[dict[str, Any]] = mapped_column(default=default_schedule_config, nullable=False)
    daily_budget_usd: Mapped[float] = mapped_column(Float, nullable=False, default=10.0)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="ACTIVE")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    connected_accounts: Mapped[list["ConnectedAccount"]] = relationship(
        back_populates="channel", cascade="all, delete-orphan"
    )


class ConnectedAccount(Base):
    __tablename__ = "connected_accounts"
    __table_args__ = (Index("ix_connected_accounts_channel_platform", "channel_id", "platform"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    channel_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("channels.id", ondelete="CASCADE"), nullable=False
    )
    platform: Mapped[str] = mapped_column(String(32), nullable=False)  # youtube | instagram
    external_account_id: Mapped[str] = mapped_column(String(160), nullable=False)
    display_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    encrypted_credentials: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    daily_quota_used: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    quota_reset_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="CONNECTED")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    channel: Mapped[Channel] = relationship(back_populates="connected_accounts")
