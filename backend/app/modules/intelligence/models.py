"""External intelligence, ingestion, knowledge, and competitor ORM models."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class IntelligenceSource(Base):
    __tablename__ = "intelligence_sources"
    __table_args__ = (Index("ix_intel_sources_ws_status", "workspace_id", "status"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    channel_id: Mapped[UUID | None] = mapped_column(
        Uuid, ForeignKey("channels.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    source_type: Mapped[str] = mapped_column(
        String(48), nullable=False
    )  # trends | competitor | audience | platform
    source_url: Mapped[str] = mapped_column(String(1024), nullable=False)
    access_method: Mapped[str] = mapped_column(
        String(48), nullable=False
    )  # official_api | rss_feed | user_provided
    niche: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    reliability_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.7)
    monitoring_interval_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=360)
    failure_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    suspended_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    permission_notes: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    retention_days: Mapped[int] = mapped_column(Integer, nullable=False, default=90)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="ACTIVE")
    last_fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_failed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class SourceFetchRun(Base):
    __tablename__ = "source_fetch_runs"
    __table_args__ = (Index("ix_fetch_runs_source_started", "source_id", "started_at"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    source_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("intelligence_sources.id", ondelete="CASCADE"), nullable=False
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="RUNNING")
    error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    error_message: Mapped[str | None] = mapped_column(String(500), nullable=True)
    items_fetched: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    items_processed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class ExternalContentItem(Base):
    __tablename__ = "external_content_items"
    __table_args__ = (
        UniqueConstraint("source_id", "external_id", name="uq_ext_content_source_ext_id"),
        Index("ix_ext_content_source_fetched", "source_id", "fetched_at"),
        Index("ix_ext_content_hash", "content_hash"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    source_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("intelligence_sources.id", ondelete="CASCADE"), nullable=False
    )
    source_fetch_run_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("source_fetch_runs.id", ondelete="CASCADE"), nullable=False
    )
    external_id: Mapped[str | None] = mapped_column(String(256), nullable=True)
    canonical_url: Mapped[str] = mapped_column(String(1024), nullable=False)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    language: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    content_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    sanitized_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_outdated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    near_duplicate_of_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(default=dict, nullable=False)


class KnowledgeItem(Base):
    __tablename__ = "knowledge_items"
    __table_args__ = (
        Index("ix_knowledge_scope_status", "workspace_id", "scope_channel_id", "verification_status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    scope_channel_id: Mapped[UUID | None] = mapped_column(
        Uuid, ForeignKey("channels.id", ondelete="SET NULL"), nullable=True
    )
    category: Mapped[str] = mapped_column(String(80), nullable=False)
    claim_text: Mapped[str] = mapped_column(Text, nullable=False)
    knowledge_type: Mapped[str] = mapped_column(
        String(32), nullable=False
    )  # fact|opinion|prediction|observation|hypothesis
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.5)
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="EXTRACTED")
    relevance_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.5)
    contradiction_refs: Mapped[list[Any]] = mapped_column(default=list, nullable=False)
    usage_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    review_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    evidences: Mapped[list["KnowledgeEvidence"]] = relationship(
        back_populates="knowledge_item", cascade="all, delete-orphan"
    )


class KnowledgeEvidence(Base):
    __tablename__ = "knowledge_evidence"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    knowledge_item_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("knowledge_items.id", ondelete="CASCADE"), nullable=False
    )
    external_content_item_id: Mapped[UUID | None] = mapped_column(
        Uuid, ForeignKey("external_content_items.id", ondelete="SET NULL"), nullable=True
    )
    research_claim_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    evidence_type: Mapped[str] = mapped_column(String(32), nullable=False, default="supporting")
    relevance: Mapped[float] = mapped_column(Float, nullable=False, default=0.8)
    note: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    knowledge_item: Mapped[KnowledgeItem] = relationship(back_populates="evidences")


class CompetitorSource(Base):
    __tablename__ = "competitor_sources"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    channel_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("channels.id", ondelete="CASCADE"), nullable=False
    )
    platform: Mapped[str] = mapped_column(String(32), nullable=False)
    creator_identifier: Mapped[str] = mapped_column(String(160), nullable=False)
    display_name: Mapped[str] = mapped_column(String(160), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="ACTIVE")
    last_observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class IntelligenceObservation(Base):
    __tablename__ = "intelligence_observations"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    competitor_source_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("competitor_sources.id", ondelete="CASCADE"), nullable=False
    )
    channel_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("channels.id", ondelete="CASCADE"), nullable=False
    )
    observation_period: Mapped[str] = mapped_column(String(64), nullable=False)
    patterns: Mapped[dict[str, Any]] = mapped_column(default=dict, nullable=False)
    data_availability: Mapped[dict[str, Any]] = mapped_column(default=dict, nullable=False)
    sources: Mapped[list[Any]] = mapped_column(default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
