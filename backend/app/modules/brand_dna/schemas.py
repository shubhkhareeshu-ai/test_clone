"""Pydantic schemas for Brand DNA and dynamic genre switching."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class BrandDnaProfile(BaseModel):
    channel_description: str = ""
    niche: str = ""
    sub_niches: list[str] = Field(default_factory=list)
    target_audience: str = "General curious viewers"
    language: str = "English"
    tone_and_style: str = "Engaging, crisp, authoritative yet accessible"
    content_categories: list[str] = Field(default_factory=list)
    storytelling_approaches: list[str] = Field(default_factory=lambda: ["curiosity-gap", "documentary"])
    visual_identity: dict[str, Any] = Field(
        default_factory=lambda: {"aspect_ratios": ["16:9", "9:16"], "caption_style": "bold_highlighted"}
    )
    voice_preferences: dict[str, Any] = Field(
        default_factory=lambda: {"provider": "elevenlabs", "pace": "energetic"}
    )
    content_formats: list[str] = Field(
        default_factory=lambda: ["longform_5m", "derived_short", "standalone_short"]
    )
    restricted_topics: list[str] = Field(default_factory=list)
    originality_requirements: str = "Strictly original script and visuals; no copied scripts or branding."
    publishing_preferences: dict[str, Any] = Field(default_factory=dict)


class CreateBrandDnaVersionRequest(BaseModel):
    genre_topic: str = Field(min_length=2, max_length=160)
    profile: BrandDnaProfile


class GenreSwitchRequest(BaseModel):
    new_genre: str = Field(min_length=2, max_length=160)
    sub_niches: list[str] = Field(default_factory=list)
    retain_style_memory: bool = True
    reason: str = Field(default="Operator genre update", max_length=300)


class BrandDnaVersionOut(BaseModel):
    id: UUID
    channel_id: UUID
    version_number: int
    genre_topic: str
    profile: dict[str, Any]
    effective_from: datetime
    created_by: UUID
    created_at: datetime
