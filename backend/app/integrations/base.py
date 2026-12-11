"""Provider abstraction interfaces (TECH_ARCHITECTURE Section 8.2 & PRD Section 14.7)."""

from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, Field


class LLMRequest(BaseModel):
    prompt: str
    system_prompt: str = ""
    model: str | None = None
    temperature: float = 0.4
    max_tokens: int = 2048
    response_schema: dict[str, Any] | None = None


class LLMResponse(BaseModel):
    text: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    estimated_cost_usd: float = 0.0


class SearchRequest(BaseModel):
    query: str
    limit: int = 10
    language: str = "en"


class TTSRequest(BaseModel):
    text: str
    voice_id: str = "default"
    language: str = "en"


class ImageRequest(BaseModel):
    prompt: str
    aspect_ratio: str = "16:9"


class StockMediaRequest(BaseModel):
    query: str
    aspect_ratio: str = "16:9"
    limit: int = 5


class VideoGenerationRequest(BaseModel):
    prompt: str
    duration_sec: int = 5
    aspect_ratio: str = "16:9"


class PublishRequest(BaseModel):
    channel_id: str
    platform: str
    media_url: str
    title: str
    caption: str = ""
    tags: list[str] = Field(default_factory=list)


@runtime_checkable
class LLMProvider(Protocol):
    provider_id: str

    async def generate(self, request: LLMRequest) -> LLMResponse: ...


@runtime_checkable
class SearchProvider(Protocol):
    provider_id: str

    async def search(self, request: SearchRequest) -> list[dict[str, Any]]: ...


@runtime_checkable
class TTSProvider(Protocol):
    provider_id: str

    async def synthesize(self, request: TTSRequest) -> dict[str, Any]: ...


@runtime_checkable
class ImageProvider(Protocol):
    provider_id: str

    async def generate(self, request: ImageRequest) -> dict[str, Any]: ...


@runtime_checkable
class StockMediaProvider(Protocol):
    provider_id: str

    async def search_clips(self, request: StockMediaRequest) -> list[dict[str, Any]]: ...


@runtime_checkable
class VideoProvider(Protocol):
    provider_id: str

    async def generate(self, request: VideoGenerationRequest) -> dict[str, Any]: ...


@runtime_checkable
class StorageProvider(Protocol):
    provider_id: str

    async def put_object(
        self, key: str, data: bytes, content_type: str = "application/octet-stream"
    ) -> str: ...
    async def get_presigned_url(self, key: str, expires_in_sec: int = 900) -> str: ...


@runtime_checkable
class SocialPlatformAdapter(Protocol):
    platform: str

    async def validate_account(self, account_id: str) -> bool: ...
    async def publish(self, request: PublishRequest) -> dict[str, Any]: ...


@runtime_checkable
class AnalyticsProvider(Protocol):
    platform: str

    async def fetch_metrics(self, platform_content_id: str) -> dict[str, Any]: ...
