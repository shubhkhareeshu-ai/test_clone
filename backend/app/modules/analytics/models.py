"""Analytics ORM models: metric definitions, snapshots, and diagnosis reports."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class MetricDefinition(Base):
    __tablename__ = "metric_definitions"
    __table_args__ = (
        UniqueConstraint("platform", "metric_name", "definition_version", name="uq_metric_def"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)  # youtube | instagram
    metric_name: Mapped[str] = mapped_column(String(80), nullable=False)
    definition_version: Mapped[str] = mapped_column(String(24), nullable=False, default="v1")
    unit: Mapped[str] = mapped_column(String(32), nullable=False)
    description: Mapped[str] = mapped_column(String(400), nullable=False, default="")


class AnalyticsSnapshot(Base):
    __tablename__ = "analytics_snapshots"
    __table_args__ = (
        Index("ix_analytics_job_period", "content_job_id", "measurement_period"),
        Index("ix_analytics_channel_observed", "channel_id", "observed_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    channel_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("channels.id", ondelete="CASCADE"), nullable=False
    )
    content_job_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("content_jobs.id", ondelete="CASCADE"), nullable=False
    )
    publishing_record_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("publishing_records.id", ondelete="CASCADE"), nullable=False
    )
    metric_definition_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("metric_definitions.id", ondelete="RESTRICT"), nullable=False
    )
    # Must remain NULL when data_status != AVAILABLE (missing metrics are never stored as zero).
    metric_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    measurement_period: Mapped[str] = mapped_column(String(16), nullable=False)  # 1h, 6h, 24h, 72h, 7d, 30d
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    data_status: Mapped[str] = mapped_column(String(32), nullable=False, default="AVAILABLE")
    source_payload: Mapped[dict[str, Any]] = mapped_column(default=dict, nullable=False)


class DiagnosisReport(Base):
    __tablename__ = "diagnosis_reports"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    channel_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("channels.id", ondelete="CASCADE"), nullable=False
    )
    content_job_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("content_jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    problem: Mapped[str] = mapped_column(String(160), nullable=False)
    relevant_metrics: Mapped[dict[str, Any]] = mapped_column(default=dict, nullable=False)
    comparison_group_summary: Mapped[dict[str, Any]] = mapped_column(default=dict, nullable=False)
    comparability_level: Mapped[str] = mapped_column(String(32), nullable=False)
    supporting_evidence: Mapped[list[Any]] = mapped_column(default=list, nullable=False)
    possible_explanations: Mapped[list[Any]] = mapped_column(default=list, nullable=False)
    alternative_explanations: Mapped[list[Any]] = mapped_column(default=list, nullable=False)
    confidence: Mapped[str] = mapped_column(String(32), nullable=False, default="low")
    recommended_next_action: Mapped[str] = mapped_column(String(400), nullable=False)
    experiment_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
