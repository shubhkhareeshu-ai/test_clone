"""QA report ORM model."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import DateTime, ForeignKey, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class QaReport(Base):
    __tablename__ = "qa_reports"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    content_job_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("content_jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    content_version_ref: Mapped[str] = mapped_column(String(120), nullable=False)
    overall_status: Mapped[str] = mapped_column(
        String(32), nullable=False
    )  # PASS | WARNING | FAIL | NEEDS_HUMAN_REVIEW
    checks: Mapped[list[Any]] = mapped_column(default=list, nullable=False)
    blocking_failures: Mapped[list[Any]] = mapped_column(default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
