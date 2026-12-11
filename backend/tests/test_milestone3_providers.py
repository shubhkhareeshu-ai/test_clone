"""Milestone 3 Provider Layer verification tests."""

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.integrations.base import (
    ImageProvider,
    ImageRequest,
    LLMProvider,
    LLMRequest,
    SearchProvider,
    SearchRequest,
    StockMediaProvider,
    StockMediaRequest,
    StorageProvider,
    TTSProvider,
    TTSRequest,
    VideoGenerationRequest,
    VideoProvider,
)
from app.integrations.image.providers import StubImageProvider
from app.integrations.llm.providers import ProviderCallError, StubLLMProvider
from app.integrations.search.providers import StubSearchProvider
from app.integrations.stock.providers import StubStockMediaProvider
from app.integrations.storage.providers import LocalFileStorageProvider
from app.integrations.tts.providers import StubTTSProvider
from app.integrations.video.providers import StubVideoProvider
from app.modules.providers.gateway import BudgetContext, BudgetPolicy, ProviderGateway
from app.modules.providers.schemas import ProviderRegistry
from app.modules.users.audit_models import AuditLog


class OutageLLMProvider:
    def __init__(self, provider_id: str = "gemini_primary", category: str = "outage") -> None:
        self.provider_id = provider_id
        self.category = category

    async def generate(self, request: LLMRequest):
        raise ProviderCallError(self.category, f"Simulated {self.category}")


async def _auth_headers(client, email: str = "m3@example.com") -> dict[str, str]:
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Provider Tester",
            "workspace_name": "M3 Studio",
        },
    )
    assert resp.status_code == 201
    data = resp.json()["data"]
    return {
        "Authorization": f"Bearer {data['access_token']}",
        "X-Workspace-ID": data["workspaces"][0]["id"],
    }


async def test_all_adapters_implement_protocols_and_local_storage(tmp_path):
    assert isinstance(StubLLMProvider(), LLMProvider)
    assert isinstance(StubSearchProvider(), SearchProvider)
    assert isinstance(StubTTSProvider(), TTSProvider)
    assert isinstance(StubImageProvider(), ImageProvider)
    assert isinstance(StubStockMediaProvider(), StockMediaProvider)
    assert isinstance(StubVideoProvider(), VideoProvider)

    storage = LocalFileStorageProvider(base_dir=tmp_path)
    assert isinstance(storage, StorageProvider)

    key = await storage.put_object("renders/job1/video.mp4", b"video-bytes", "video/mp4")
    assert key == "renders/job1/video.mp4"
    assert await storage.get_bytes(key) == b"video-bytes"
    signed = await storage.get_presigned_url(key, expires_in_sec=300)
    assert "sig=" in signed and "expires=" in signed

    tts_out = await StubTTSProvider().synthesize(TTSRequest(text="Hello world test"))
    assert len(tts_out["word_timestamps"]) == 3
    img_out = await StubImageProvider().generate(ImageRequest(prompt="Futuristic lab"))
    assert len(img_out["image_bytes"]) > 0
    clips = await StubStockMediaProvider().search_clips(StockMediaRequest(query="AI chip"))
    assert len(clips) >= 1
    vid_out = await StubVideoProvider().generate(VideoGenerationRequest(prompt="Rocket launch"))
    assert vid_out["status"] == "COMPLETED"
    search_out = await StubSearchProvider().search(SearchRequest(query="AI news"))
    assert len(search_out) == 1


async def test_config_swap_outage_fallback_and_credentials_block(client, db_session: AsyncSession):
    headers = await _auth_headers(client, "swap@example.com")

    reg = ProviderRegistry()
    reg.register("llm", "gemini_primary", StubLLMProvider("gemini_primary", "gemini-2.5-flash"))
    reg.register("llm", "openai_fallback", StubLLMProvider("openai_fallback", "gpt-4o-mini"))
    gateway = ProviderGateway(registry=reg)

    # 1. Disable primary via API config -> gateway routes to fallback seamlessly.
    await client.patch(
        "/api/v1/providers/gemini_primary/toggle",
        headers=headers,
        json={"is_enabled": False},
    )
    res = await gateway.execute(
        db_session,
        provider_type="llm",
        operation="script_gen",
        call_fn=lambda p: p.generate(LLMRequest(prompt="Explain quantum chips")),
    )
    assert res.provider_id == "openai_fallback"

    # 2. Re-enable primary with simulated outage -> automatic fallback + audit log.
    await client.patch(
        "/api/v1/providers/gemini_primary/toggle",
        headers=headers,
        json={"is_enabled": True},
    )
    reg.register("llm", "gemini_primary", OutageLLMProvider("gemini_primary", "outage"))
    fallback_res = await gateway.execute(
        db_session,
        provider_type="llm",
        operation="script_gen",
        preferred_provider_id="gemini_primary",
        call_fn=lambda p: p.generate(LLMRequest(prompt="Retry on outage")),
    )
    assert fallback_res.used_fallback is True
    assert fallback_res.provider_id == "openai_fallback"

    audit = await db_session.scalar(select(AuditLog).where(AuditLog.action == "provider.fallback_used"))
    assert audit is not None

    # 3. Invalid credentials must block instead of silently falling back.
    reg.register("llm", "gemini_primary", OutageLLMProvider("gemini_primary", "invalid_credentials"))
    with pytest.raises(AppError) as exc_info:
        await gateway.execute(
            db_session,
            provider_type="llm",
            operation="script_gen",
            preferred_provider_id="gemini_primary",
            call_fn=lambda p: p.generate(LLMRequest(prompt="Should block")),
        )
    assert exc_info.value.code == "PROVIDER_INVALID_CREDENTIALS"


async def test_capability_filtering_budget_guard_and_usage_api(client, db_session: AsyncSession):
    headers = await _auth_headers(client, "budget@example.com")

    reg = ProviderRegistry()
    reg.register("tts", "elevenlabs_primary", StubTTSProvider("elevenlabs_primary"))
    reg.register("tts", "openai_tts_fallback", StubTTSProvider("openai_tts_fallback"))
    gateway = ProviderGateway(registry=reg)

    # Requesting word_timestamps=True must select elevenlabs_primary even if fallback preferred.
    tts_res = await gateway.execute(
        db_session,
        provider_type="tts",
        operation="voiceover",
        preferred_provider_id="openai_tts_fallback",
        required_capabilities={"word_timestamps": True},
        estimated_cost_usd=0.25,
        budget=BudgetContext(daily_limit_usd=0.50, policy=BudgetPolicy.STOP),
        call_fn=lambda p: p.synthesize(TTSRequest(text="Capability test")),
    )
    assert tts_res.provider_id == "elevenlabs_primary"

    # Next call exceeds 0.50 daily limit -> STOP raises 402 BUDGET_EXCEEDED_STOP.
    with pytest.raises(AppError) as exc_info:
        await gateway.execute(
            db_session,
            provider_type="tts",
            operation="voiceover",
            estimated_cost_usd=0.40,
            budget=BudgetContext(daily_limit_usd=0.50, policy=BudgetPolicy.STOP),
            call_fn=lambda p: p.synthesize(TTSRequest(text="Over budget")),
        )
    assert exc_info.value.code == "BUDGET_EXCEEDED_STOP"

    # Under USE_APPROVED_FALLBACK, routes with warning and records usage.
    warn_res = await gateway.execute(
        db_session,
        provider_type="tts",
        operation="voiceover",
        preferred_provider_id="elevenlabs_primary",
        estimated_cost_usd=0.40,
        budget=BudgetContext(daily_limit_usd=0.50, policy=BudgetPolicy.USE_APPROVED_FALLBACK),
        call_fn=lambda p: p.synthesize(TTSRequest(text="Fallback budget")),
    )
    assert warn_res.warnings is not None

    usage = (await client.get("/api/v1/providers/usage", headers=headers)).json()["data"]
    assert len(usage["summary"]) >= 1
    assert len(usage["recent"]) == 2
