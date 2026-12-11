"""Provider registry and usage tracking ORM models."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import Boolean, DateTime, Float, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class ProviderConfig(Base):
    __tablename__ = "provider_configs"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    provider_id: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    provider_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    model_or_version: Mapped[str] = mapped_column(String(120), nullable=False)
    capabilities: Mapped[dict[str, Any]] = mapped_column(default=dict, nullable=False)
    rate_limits: Mapped[dict[str, Any]] = mapped_column(default=dict, nullable=False)
    timeout_sec: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    cost_model: Mapped[dict[str, Any]] = mapped_column(default=dict, nullable=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    fallback_eligible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ProviderUsage(Base):
    __tablename__ = "provider_usage"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    content_job_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True, index=True)
    agent_run_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True, index=True)
    provider_id: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    model_or_tier: Mapped[str] = mapped_column(String(120), nullable=False)
    operation: Mapped[str] = mapped_column(String(80), nullable=False)
    input_units: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    output_units: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    actual_cost_usd: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
