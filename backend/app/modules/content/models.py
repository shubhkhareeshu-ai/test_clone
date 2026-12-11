"""Content jobs, storytelling techniques, and versioned script ORM models."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class StorytellingTechnique(Base):
    __tablename__ = "storytelling_techniques"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    pattern_type: Mapped[str] = mapped_column(String(64), nullable=False)
    structure_template: Mapped[dict[str, Any]] = mapped_column(default=dict, nullable=False)
    description: Mapped[str] = mapped_column(String(500), nullable=False, default="")


class ContentJob(Base):
    __tablename__ = "content_jobs"
    __table_args__ = (Index("ix_content_jobs_channel_status", "channel_id", "status"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    channel_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("channels.id", ondelete="CASCADE"), nullable=False
    )
    opportunity_id: Mapped[UUID | None] = mapped_column(
        Uuid, ForeignKey("content_opportunities.id", ondelete="SET NULL"), nullable=True
    )
    parent_job_id: Mapped[UUID | None] = mapped_column(
        Uuid, ForeignKey("content_jobs.id", ondelete="SET NULL"), nullable=True
    )
    brand_dna_version_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("brand_dna_versions.id", ondelete="RESTRICT"), nullable=False
    )
    strategy_version_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("strategy_versions.id", ondelete="RESTRICT"), nullable=False
    )
    stream_type: Mapped[str] = mapped_column(String(32), nullable=False, default="longform_5m")
    input_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="ai_opportunity")
    user_concept_prompt: Mapped[str | None] = mapped_column(Text, nullable=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    format: Mapped[str] = mapped_column(String(16), nullable=False, default="16:9")
    target_duration_sec: Mapped[int] = mapped_column(Integer, nullable=False, default=300)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="TOPIC_APPROVED")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ScriptVersion(Base):
    __tablename__ = "script_versions"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    content_job_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("content_jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    research_dossier_id: Mapped[UUID | None] = mapped_column(
        Uuid, ForeignKey("research_dossiers.id", ondelete="SET NULL"), nullable=True
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    storytelling_pattern: Mapped[str] = mapped_column(String(64), nullable=False)
    hook: Mapped[str] = mapped_column(Text, nullable=False)
    alternative_hooks: Mapped[list[Any]] = mapped_column(default=list, nullable=False)
    script_content: Mapped[dict[str, Any]] = mapped_column(default=dict, nullable=False)
    claim_refs: Mapped[list[Any]] = mapped_column(default=list, nullable=False)
    originality_score: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    originality_passed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="DRAFT")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
