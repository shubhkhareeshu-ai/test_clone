"""Provider configuration, default seeding, and usage tracking service."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.modules.providers.models import ProviderConfig, ProviderUsage
from app.modules.providers.schemas import ProviderConfigCreateRequest, ProviderConfigOut

DEFAULT_PROVIDERS: list[dict] = [
    {
        "provider_id": "gemini_primary",
        "provider_type": "llm",
        "model_or_version": "gemini-3.5-flash-lite",
        "capabilities": {"structured_json": True, "vision": True},
        "rate_limits": {"rpm": 60},
        "timeout_sec": 60,
        "cost_model": {"input_per_1m_usd": 0.15, "output_per_1m_usd": 0.60},
        "is_enabled": True,
        "fallback_eligible": True,
    },
    {
        "provider_id": "openai_fallback",
        "provider_type": "llm",
        "model_or_version": "gpt-4o-mini",
        "capabilities": {"structured_json": True, "vision": True},
        "rate_limits": {"rpm": 60},
        "timeout_sec": 60,
        "cost_model": {"input_per_1m_usd": 0.15, "output_per_1m_usd": 0.60},
        "is_enabled": True,
        "fallback_eligible": True,
    },
    {
        "provider_id": "elevenlabs_primary",
        "provider_type": "tts",
        "model_or_version": "eleven_multilingual_v2",
        "capabilities": {"word_timestamps": True, "languages": ["en", "hi"]},
        "rate_limits": {"concurrent": 3},
        "timeout_sec": 120,
        "cost_model": {"per_1k_chars_usd": 0.18},
        "is_enabled": True,
        "fallback_eligible": True,
    },
    {
        "provider_id": "pexels_stock",
        "provider_type": "stock",
        "model_or_version": "v1",
        "capabilities": {"video": True, "orientations": ["16:9", "9:16"]},
        "rate_limits": {"rph": 200},
        "timeout_sec": 30,
        "cost_model": {"per_request_usd": 0.0},
        "is_enabled": True,
        "fallback_eligible": True,
    },
    {
        "provider_id": "veo_genai",
        "provider_type": "video",
        "model_or_version": "veo-2.0",
        "capabilities": {"async_polling": True, "aspect_ratios": ["16:9", "9:16"]},
        "rate_limits": {"rpm": 10},
        "timeout_sec": 300,
        "cost_model": {"per_second_usd": 0.05},
        "is_enabled": True,
        "fallback_eligible": False,
    },
    {
        "provider_id": "google_news_rss",
        "provider_type": "search",
        "model_or_version": "rss-v1",
        "capabilities": {"news_rss": True},
        "rate_limits": {"rpm": 30},
        "timeout_sec": 20,
        "cost_model": {"per_request_usd": 0.0},
        "is_enabled": True,
        "fallback_eligible": True,
    },
    {
        "provider_id": "gemini_imagen",
        "provider_type": "image",
        "model_or_version": "imagen-3.0",
        "capabilities": {"aspect_ratios": ["16:9", "9:16"]},
        "rate_limits": {"rpm": 20},
        "timeout_sec": 90,
        "cost_model": {"per_image_usd": 0.03},
        "is_enabled": True,
        "fallback_eligible": True,
    },
    {
        "provider_id": "openai_tts_fallback",
        "provider_type": "tts",
        "model_or_version": "gpt-4o-mini-tts",
        "capabilities": {"word_timestamps": False},
        "rate_limits": {"concurrent": 5},
        "timeout_sec": 120,
        "cost_model": {"per_1k_chars_usd": 0.015},
        "is_enabled": True,
        "fallback_eligible": True,
    },
    # --- Open-Source & Zero-Cost Providers ---
    {
        "provider_id": "ollama_local",
        "provider_type": "llm",
        "model_or_version": "qwen2.5:3b",
        "capabilities": {"structured_json": True, "vision": False, "open_source": True, "local": True},
        "rate_limits": {"rpm": 120},
        "timeout_sec": 120,
        "cost_model": {"per_1m_usd": 0.0},
        "is_enabled": True,
        "fallback_eligible": True,
    },
    {
        "provider_id": "groq_free",
        "provider_type": "llm",
        "model_or_version": "llama-3.3-70b-versatile",
        "capabilities": {"structured_json": True, "open_source": True, "free_tier": True},
        "rate_limits": {"rpm": 30},
        "timeout_sec": 60,
        "cost_model": {"per_1m_usd": 0.0},
        "is_enabled": True,
        "fallback_eligible": True,
    },
    {
        "provider_id": "openrouter_free",
        "provider_type": "llm",
        "model_or_version": "meta-llama/llama-3.3-70b-instruct:free",
        "capabilities": {"structured_json": True, "open_source": True, "free_tier": True},
        "rate_limits": {"rpm": 20},
        "timeout_sec": 60,
        "cost_model": {"per_1m_usd": 0.0},
        "is_enabled": True,
        "fallback_eligible": True,
    },
    {
        "provider_id": "edge_tts_free",
        "provider_type": "tts",
        "model_or_version": "en-IN-PrabhatNeural",
        "capabilities": {"word_timestamps": True, "languages": ["en", "hi"], "free_tier": True},
        "rate_limits": {"concurrent": 4},
        "timeout_sec": 60,
        "cost_model": {"per_1k_chars_usd": 0.0},
        "is_enabled": True,
        "fallback_eligible": True,
    },
    {
        "provider_id": "piper_tts_local",
        "provider_type": "tts",
        "model_or_version": "piper-onnx",
        "capabilities": {"word_timestamps": False, "open_source": True, "local": True},
        "rate_limits": {"concurrent": 2},
        "timeout_sec": 60,
        "cost_model": {"per_1k_chars_usd": 0.0},
        "is_enabled": True,
        "fallback_eligible": True,
    },
    {
        "provider_id": "pixabay_stock",
        "provider_type": "stock",
        "model_or_version": "v1",
        "capabilities": {"video": True, "orientations": ["16:9", "9:16"], "free_tier": True},
        "rate_limits": {"rph": 100},
        "timeout_sec": 30,
        "cost_model": {"per_request_usd": 0.0},
        "is_enabled": True,
        "fallback_eligible": True,
    },
    {
        "provider_id": "wikimedia_commons",
        "provider_type": "stock",
        "model_or_version": "commons-api",
        "capabilities": {"video": True, "open_source": True, "zero_key": True},
        "rate_limits": {"rpm": 60},
        "timeout_sec": 20,
        "cost_model": {"per_request_usd": 0.0},
        "is_enabled": True,
        "fallback_eligible": True,
    },
    {
        "provider_id": "pollinations_free",
        "provider_type": "image",
        "model_or_version": "flux",
        "capabilities": {"aspect_ratios": ["16:9", "9:16"], "free_tier": True, "zero_key": True},
        "rate_limits": {"rpm": 20},
        "timeout_sec": 45,
        "cost_model": {"per_image_usd": 0.0},
        "is_enabled": True,
        "fallback_eligible": True,
    },
    {
        "provider_id": "comfyui_image",
        "provider_type": "image",
        "model_or_version": "comfyui-flux-sdxl",
        "capabilities": {"aspect_ratios": ["16:9", "9:16"], "open_source": True, "local": True},
        "rate_limits": {"concurrent": 1},
        "timeout_sec": 120,
        "cost_model": {"per_image_usd": 0.0},
        "is_enabled": True,
        "fallback_eligible": True,
    },
    {
        "provider_id": "comfyui_video",
        "provider_type": "video",
        "model_or_version": "comfyui-wan2.1-ltx",
        "capabilities": {
            "async_polling": True,
            "aspect_ratios": ["16:9", "9:16"],
            "open_source": True,
            "local": True,
        },
        "rate_limits": {"concurrent": 1},
        "timeout_sec": 300,
        "cost_model": {"per_second_usd": 0.0},
        "is_enabled": True,
        "fallback_eligible": True,
    },
]


def _to_out(cfg: ProviderConfig) -> ProviderConfigOut:
    safe_caps = {k: v for k, v in (cfg.capabilities or {}).items() if k != "encrypted_api_key"}
    return ProviderConfigOut(
        id=cfg.id,
        provider_id=cfg.provider_id,
        provider_type=cfg.provider_type,
        model_or_version=cfg.model_or_version,
        capabilities=safe_caps,
        rate_limits=cfg.rate_limits,
        timeout_sec=cfg.timeout_sec,
        cost_model=cfg.cost_model,
        is_enabled=cfg.is_enabled,
        fallback_eligible=cfg.fallback_eligible,
        created_at=cfg.created_at,
    )


async def ensure_default_providers(db: AsyncSession) -> None:
    existing_rows = {
        r.provider_id: r for r in (await db.scalars(select(ProviderConfig))).all()
    }
    changed = False
    for item in DEFAULT_PROVIDERS:
        if item["provider_id"] not in existing_rows:
            db.add(ProviderConfig(**item))
            changed = True
    # Upgrade deprecated Gemini 2.5 Flash default to current Gemini 3.5 Flash Lite
    gemini_row = existing_rows.get("gemini_primary")
    if gemini_row and gemini_row.model_or_version == "gemini-2.5-flash":
        gemini_row.model_or_version = "gemini-3.5-flash-lite"
        changed = True
    # Ensure existing comfyui_video rows expose local=True so the UI shows the Local URL input
    comfy_vid_row = existing_rows.get("comfyui_video")
    if comfy_vid_row and not (comfy_vid_row.capabilities or {}).get("local"):
        caps = dict(comfy_vid_row.capabilities or {})
        caps["local"] = True
        comfy_vid_row.capabilities = caps
        if comfy_vid_row.timeout_sec < 300:
            comfy_vid_row.timeout_sec = 300
        changed = True
    if changed:
        await db.commit()


async def list_provider_configs(db: AsyncSession) -> list[ProviderConfigOut]:
    await ensure_default_providers(db)
    rows = (
        await db.scalars(
            select(ProviderConfig).order_by(ProviderConfig.provider_type, ProviderConfig.provider_id)
        )
    ).all()
    return [_to_out(r) for r in rows]


async def upsert_provider_config(db: AsyncSession, payload: ProviderConfigCreateRequest) -> ProviderConfigOut:
    existing = await db.scalar(
        select(ProviderConfig).where(ProviderConfig.provider_id == payload.provider_id)
    )
    if existing:
        existing.provider_type = payload.provider_type
        existing.model_or_version = payload.model_or_version
        existing.capabilities = payload.capabilities
        existing.rate_limits = payload.rate_limits
        existing.timeout_sec = payload.timeout_sec
        existing.cost_model = payload.cost_model
        existing.is_enabled = payload.is_enabled
        existing.fallback_eligible = payload.fallback_eligible
        cfg = existing
    else:
        cfg = ProviderConfig(**payload.model_dump())
        db.add(cfg)
    await db.commit()
    await db.refresh(cfg)
    return _to_out(cfg)


async def toggle_provider(db: AsyncSession, provider_id: str, enabled: bool) -> ProviderConfigOut:
    await ensure_default_providers(db)
    cfg = await db.scalar(select(ProviderConfig).where(ProviderConfig.provider_id == provider_id))
    if not cfg:
        raise AppError("PROVIDER_NOT_FOUND", f"Provider '{provider_id}' not found.", status_code=404)
    cfg.is_enabled = enabled
    await db.commit()
    await db.refresh(cfg)
    return _to_out(cfg)


async def record_provider_usage(
    db: AsyncSession,
    *,
    provider_id: str,
    model_or_tier: str,
    operation: str,
    input_units: float,
    output_units: float,
    estimated_cost_usd: float,
    actual_cost_usd: float | None = None,
) -> ProviderUsage:
    row = ProviderUsage(
        provider_id=provider_id,
        model_or_tier=model_or_tier,
        operation=operation,
        input_units=input_units,
        output_units=output_units,
        estimated_cost_usd=estimated_cost_usd,
        actual_cost_usd=actual_cost_usd,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row
