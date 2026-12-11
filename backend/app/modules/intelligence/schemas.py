"""Pydantic schemas for external intelligence, knowledge, and competitor endpoints."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field


class SourceCreateRequest(BaseModel):
    channel_id: UUID | None = None
    name: str = Field(min_length=2, max_length=160)
    source_type: Literal["trends", "competitor", "audience", "platform", "storytelling", "production"]
    source_url: str = Field(min_length=5, max_length=1024)
    access_method: Literal[
        "official_api", "rss_feed", "public_webpage", "user_provided", "third_party_provider"
    ]
    niche: str = Field(default="", max_length=160)
    reliability_score: float = Field(default=0.75, ge=0.0, le=1.0)
    monitoring_interval_minutes: int = Field(default=360, ge=5, le=43200)
    permission_notes: str = Field(default="", max_length=500)


class SourceUpdateRequest(BaseModel):
    status: Literal["ACTIVE", "DISABLED", "ARCHIVED"] | None = None
    reliability_score: float | None = Field(default=None, ge=0.0, le=1.0)
    monitoring_interval_minutes: int | None = Field(default=None, ge=5, le=43200)


class SourceFetchRequest(BaseModel):
    items: list[dict[str, Any]] | None = None
    auto_extract: bool = True
    category: str = "industry_trend"


class KnowledgeReviewRequest(BaseModel):
    verification_status: Literal[
        "VERIFIED", "UNVERIFIED", "CONTRADICTED", "OUTDATED", "IRRELEVANT", "REJECTED", "ARCHIVED"
    ]
    note: str = Field(default="", max_length=500)


class CompetitorCreateRequest(BaseModel):
    channel_id: UUID
    platform: Literal["youtube", "instagram"]
    creator_identifier: str = Field(min_length=1, max_length=160)
    display_name: str = Field(min_length=1, max_length=160)


class CompetitorAnalyseRequest(BaseModel):
    observation_period: str = "last_30_days"
    public_videos: list[dict[str, Any]] = Field(default_factory=list)


class SourceOut(BaseModel):
    id: UUID
    workspace_id: UUID
    channel_id: UUID | None
    name: str
    source_type: str
    source_url: str
    access_method: str
    niche: str
    reliability_score: float
    monitoring_interval_minutes: int
    failure_count: int
    status: str
    last_fetched_at: datetime | None
    created_at: datetime
