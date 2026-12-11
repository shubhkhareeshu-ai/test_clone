"""Production ORM models: scene plans, scenes, media assets, EDL, renders, and packaging."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class ScenePlan(Base):
    __tablename__ = "scene_plans"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    content_job_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("content_jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    script_version_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("script_versions.id", ondelete="CASCADE"), nullable=False
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    hybrid_budget_policy: Mapped[dict[str, Any]] = mapped_column(default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="READY")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Scene(Base):
    __tablename__ = "scenes"
    __table_args__ = (Index("ix_scenes_job_number", "content_job_id", "scene_number"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    scene_plan_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("scene_plans.id", ondelete="CASCADE"), nullable=False
    )
    content_job_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("content_jobs.id", ondelete="CASCADE"), nullable=False
    )
    scene_number: Mapped[int] = mapped_column(Integer, nullable=False)
    narration_text: Mapped[str] = mapped_column(Text, nullable=False)
    estimated_duration_sec: Mapped[float] = mapped_column(Float, nullable=False, default=5.0)
    visual_description: Mapped[str] = mapped_column(Text, nullable=False)
    media_type: Mapped[str] = mapped_column(String(32), nullable=False)  # ai_video | stock_clip | image
    generation_prompt: Mapped[str] = mapped_column(Text, nullable=False)
    transition: Mapped[str] = mapped_column(String(48), nullable=False, default="cut")
    sound_requirement: Mapped[str] = mapped_column(String(80), nullable=False, default="subtle_bgm")
    is_hook_or_climax: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    selected_asset_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="PLANNED")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class MediaAsset(Base):
    __tablename__ = "media_assets"
    __table_args__ = (Index("ix_media_assets_job_type", "content_job_id", "asset_type"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    content_job_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("content_jobs.id", ondelete="CASCADE"), nullable=False
    )
    scene_id: Mapped[UUID | None] = mapped_column(
        Uuid, ForeignKey("scenes.id", ondelete="SET NULL"), nullable=True
    )
    provider: Mapped[str] = mapped_column(String(80), nullable=False)
    asset_type: Mapped[str] = mapped_column(String(32), nullable=False)
    object_key: Mapped[str] = mapped_column(String(512), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(80), nullable=False)
    checksum: Mapped[str] = mapped_column(String(128), nullable=False)
    duration_sec: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    licence_type: Mapped[str] = mapped_column(String(120), nullable=False, default="Generated / Commercial")
    rights_status: Mapped[str] = mapped_column(String(32), nullable=False, default="VALIDATED")
    prompt: Mapped[str] = mapped_column(Text, nullable=False, default="")
    reusable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class TimelineEdlVersion(Base):
    __tablename__ = "timeline_edl_versions"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    content_job_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("content_jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    edl_blueprint: Mapped[dict[str, Any]] = mapped_column(default=dict, nullable=False)
    word_timestamps: Mapped[list[Any]] = mapped_column(default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class RenderJob(Base):
    __tablename__ = "render_jobs"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    content_job_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("content_jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    timeline_edl_version_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("timeline_edl_versions.id", ondelete="RESTRICT"), nullable=False
    )
    render_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    output_asset_id: Mapped[UUID | None] = mapped_column(
        Uuid, ForeignKey("media_assets.id", ondelete="SET NULL"), nullable=True
    )
    output_profile: Mapped[str] = mapped_column(String(32), nullable=False, default="1920x1080")
    processing_log: Mapped[dict[str, Any]] = mapped_column(default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING")
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class PublishingPackage(Base):
    __tablename__ = "publishing_packages"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    content_job_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("content_jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    thumbnail_asset_id: Mapped[UUID | None] = mapped_column(
        Uuid, ForeignKey("media_assets.id", ondelete="SET NULL"), nullable=True
    )
    seo_title: Mapped[str] = mapped_column(String(300), nullable=False)
    post_caption: Mapped[str] = mapped_column(Text, nullable=False)
    tags: Mapped[list[Any]] = mapped_column(default=list, nullable=False)
    hashtags: Mapped[list[Any]] = mapped_column(default=list, nullable=False)
    chapters: Mapped[list[Any]] = mapped_column(default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
