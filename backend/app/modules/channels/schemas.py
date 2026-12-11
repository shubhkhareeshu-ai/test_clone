"""Pydantic schemas for channels and connected social accounts."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.modules.brand_dna.schemas import BrandDnaProfile


class ApprovalPolicies(BaseModel):
    longform_5m: Literal["approval_required", "autopilot"] = "approval_required"
    derived_short: Literal["approval_required", "autopilot"] = "autopilot"
    standalone_short: Literal["approval_required", "autopilot"] = "autopilot"


class ScheduleConfig(BaseModel):
    timezone: str = "Asia/Kolkata"
    longform_per_week: int = Field(default=2, ge=0, le=14)
    standalone_shorts_per_day: int = Field(default=1, ge=0, le=10)
    auto_repurpose_derived_shorts: bool = True
    derived_shorts_count: int = Field(default=3, ge=0, le=6)


class ChannelCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    primary_platform_group: str = Field(default="youtube_instagram", max_length=64)
    current_genre: str = Field(min_length=2, max_length=160)
    approval_policies: ApprovalPolicies = Field(default_factory=ApprovalPolicies)
    schedule_config: ScheduleConfig = Field(default_factory=ScheduleConfig)
    daily_budget_usd: float = Field(default=10.0, ge=0.0, le=5000.0)
    initial_brand_dna: BrandDnaProfile | None = None


class ChannelUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    primary_platform_group: str | None = Field(default=None, max_length=64)
    approval_policies: ApprovalPolicies | None = None
    schedule_config: ScheduleConfig | None = None
    daily_budget_usd: float | None = Field(default=None, ge=0.0, le=5000.0)
    status: Literal["ACTIVE", "PAUSED", "ARCHIVED"] | None = None


class ConnectAccountRequest(BaseModel):
    channel_id: UUID
    platform: Literal["youtube", "instagram"]
    external_account_id: str = Field(min_length=1, max_length=160)
    display_name: str = Field(default="", max_length=160)
    access_token: str = Field(min_length=1)
    refresh_token: str | None = None
    token_expires_at: datetime | None = None


class ConnectedAccountOut(BaseModel):
    id: UUID
    workspace_id: UUID
    channel_id: UUID
    platform: str
    external_account_id: str
    display_name: str
    token_expires_at: datetime | None
    daily_quota_used: int
    quota_reset_at: datetime | None
    status: str
    created_at: datetime


class ChannelOut(BaseModel):
    id: UUID
    workspace_id: UUID
    name: str
    primary_platform_group: str
    current_genre: str
    approval_policies: dict[str, Any]
    schedule_config: dict[str, Any]
    daily_budget_usd: float
    status: str
    created_at: datetime
    connected_accounts: list[ConnectedAccountOut] = Field(default_factory=list)
