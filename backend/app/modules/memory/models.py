"""Four-type memory architecture ORM models (Episodic, Semantic, Procedural, Channel)."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class MemoryItem(Base):
    __tablename__ = "memory_items"
    __table_args__ = (Index("ix_memory_ws_channel_type", "workspace_id", "channel_id", "memory_type"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    channel_id: Mapped[UUID | None] = mapped_column(
        Uuid, ForeignKey("channels.id", ondelete="CASCADE"), nullable=True
    )
    memory_type: Mapped[str] = mapped_column(
        String(32), nullable=False
    )  # episodic | semantic | procedural | channel
    category: Mapped[str] = mapped_column(String(80), nullable=False, default="general")
    content: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[Any]] = mapped_column(default=list, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.7)
    evidence_quality: Mapped[float] = mapped_column(Float, nullable=False, default=0.7)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="ACTIVE")
    source_reference: Mapped[dict[str, Any]] = mapped_column(default=dict, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    review_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    evidences: Mapped[list["MemoryEvidence"]] = relationship(
        back_populates="memory_item", cascade="all, delete-orphan"
    )


class MemoryEvidence(Base):
    __tablename__ = "memory_evidence"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    memory_item_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("memory_items.id", ondelete="CASCADE"), nullable=False
    )
    evidence_type: Mapped[str] = mapped_column(String(48), nullable=False)
    evidence_reference: Mapped[str] = mapped_column(String(500), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    memory_item: Mapped[MemoryItem] = relationship(back_populates="evidences")
