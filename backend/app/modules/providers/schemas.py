"""Provider registry and usage schemas."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class ProviderConfigCreateRequest(BaseModel):
    provider_id: str = Field(min_length=2, max_length=80)
    provider_type: str = Field(min_length=2, max_length=32)
    model_or_version: str = Field(min_length=1, max_length=120)
    capabilities: dict[str, Any] = Field(default_factory=dict)
    rate_limits: dict[str, Any] = Field(default_factory=dict)
    timeout_sec: int = Field(default=60, ge=5, le=600)
    cost_model: dict[str, Any] = Field(default_factory=dict)
    is_enabled: bool = True
    fallback_eligible: bool = True


class ProviderConfigOut(BaseModel):
    id: UUID
    provider_id: str
    provider_type: str
    model_or_version: str
    capabilities: dict[str, Any]
    rate_limits: dict[str, Any]
    timeout_sec: int
    cost_model: dict[str, Any]
    is_enabled: bool
    fallback_eligible: bool
    created_at: datetime


class ProviderRegistry:
    """In-memory runtime adapter registry enabling zero-code-change provider swapping."""

    def __init__(self) -> None:
        self._adapters: dict[str, dict[str, Any]] = {}

    def register(self, provider_type: str, provider_id: str, adapter: Any) -> None:
        self._adapters.setdefault(provider_type, {})[provider_id] = adapter

    def get(self, provider_type: str, provider_id: str) -> Any:
        bucket = self._adapters.get(provider_type, {})
        if provider_id not in bucket:
            raise KeyError(f"Provider '{provider_id}' not registered for type '{provider_type}'.")
        return bucket[provider_id]

    def list_types(self) -> dict[str, list[str]]:
        return {ptype: list(items.keys()) for ptype, items in self._adapters.items()}
