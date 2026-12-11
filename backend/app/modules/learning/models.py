"""Learning records, controlled experiments, and experiment results ORM models."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class LearningRecord(Base):
    __tablename__ = "learning_records"
    __table_args__ = (Index("ix_learning_channel_status", "channel_id", "status"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    channel_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("channels.id", ondelete="CASCADE"), nullable=False
    )
    learning_type: Mapped[str] = mapped_column(String(32), nullable=False)  # internal | external | combined
    category: Mapped[str] = mapped_column(String(64), nullable=False, default="hook")
    observation: Mapped[str] = mapped_column(Text, nullable=False)
    hypothesis: Mapped[str] = mapped_column(Text, nullable=False)
    alternative_explanations: Mapped[list[Any]] = mapped_column(default=list, nullable=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(default=dict, nullable=False)
    evidence_strength: Mapped[str] = mapped_column(String(32), nullable=False, default="insufficient")
    sample_size: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.3)
    risk_level: Mapped[str] = mapped_column(String(32), nullable=False, default="level_1_low")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="PROVISIONAL")
    proposed_change: Mapped[dict[str, Any]] = mapped_column(default=dict, nullable=False)
    conflict_report: Mapped[dict[str, Any] | None] = mapped_column(nullable=True)
    approval_status: Mapped[str] = mapped_column(String(32), nullable=False, default="NOT_REQUIRED")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Experiment(Base):
    __tablename__ = "experiments"
    __table_args__ = (Index("ix_experiments_channel_status", "channel_id", "status"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    learning_record_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("learning_records.id", ondelete="CASCADE"), nullable=False
    )
    channel_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("channels.id", ondelete="CASCADE"), nullable=False
    )
    hypothesis: Mapped[str] = mapped_column(Text, nullable=False)
    variable_tested: Mapped[str] = mapped_column(String(80), nullable=False)
    baseline_definition: Mapped[dict[str, Any]] = mapped_column(default=dict, nullable=False)
    comparison_method: Mapped[str] = mapped_column(String(80), nullable=False, default="peer_group_median")
    primary_metric: Mapped[str] = mapped_column(String(80), nullable=False)
    secondary_metrics: Mapped[list[Any]] = mapped_column(default=list, nullable=False)
    observation_window_hours: Mapped[int] = mapped_column(Integer, nullable=False, default=72)
    min_evidence_samples: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    success_criteria: Mapped[dict[str, Any]] = mapped_column(default=dict, nullable=False)
    stop_conditions: Mapped[dict[str, Any]] = mapped_column(default=dict, nullable=False)
    risk_level: Mapped[str] = mapped_column(String(32), nullable=False, default="level_1_low")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="RUNNING")
    outcome: Mapped[str | None] = mapped_column(
        String(32), nullable=True
    )  # SUCCESS|FAILURE|INCONCLUSIVE|INVALID
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ExperimentResult(Base):
    __tablename__ = "experiment_results"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    experiment_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("experiments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    content_job_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("content_jobs.id", ondelete="CASCADE"), nullable=False
    )
    measured_values: Mapped[dict[str, Any]] = mapped_column(default=dict, nullable=False)
    evaluation: Mapped[str] = mapped_column(String(32), nullable=False, default="RECORDED")
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
