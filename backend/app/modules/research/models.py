"""Research dossiers, factual claims, and research source ORM models."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class ResearchDossier(Base):
    __tablename__ = "research_dossiers"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    content_job_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("content_jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    research_question: Mapped[str] = mapped_column(String(400), nullable=False)
    topic_background: Mapped[str] = mapped_column(Text, nullable=False, default="")
    research_summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    timeline: Mapped[list[Any]] = mapped_column(default=list, nullable=False)
    knowledge_gaps: Mapped[list[Any]] = mapped_column(default=list, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.7)
    requires_human_review: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="READY")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    claims: Mapped[list["ResearchClaim"]] = relationship(
        back_populates="dossier", cascade="all, delete-orphan"
    )


class ResearchClaim(Base):
    __tablename__ = "research_claims"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    research_dossier_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("research_dossiers.id", ondelete="CASCADE"), nullable=False
    )
    claim_text: Mapped[str] = mapped_column(Text, nullable=False)
    claim_type: Mapped[str] = mapped_column(String(32), nullable=False, default="fact")
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="UNVERIFIED")
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.5)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    dossier: Mapped[ResearchDossier] = relationship(back_populates="claims")
    sources: Mapped[list["ResearchSource"]] = relationship(
        back_populates="claim", cascade="all, delete-orphan"
    )


class ResearchSource(Base):
    __tablename__ = "research_sources"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    research_claim_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("research_claims.id", ondelete="CASCADE"), nullable=False
    )
    source_url: Mapped[str] = mapped_column(String(1024), nullable=False)
    source_title: Mapped[str] = mapped_column(String(400), nullable=False, default="")
    source_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    accessed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    evidence_note: Mapped[str] = mapped_column(String(500), nullable=False, default="")

    claim: Mapped[ResearchClaim] = relationship(back_populates="sources")
