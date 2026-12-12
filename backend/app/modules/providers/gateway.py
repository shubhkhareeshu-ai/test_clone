"""Provider Execution Gateway, unconfigured-provider filtering, and Pre-flight Readiness Checker."""

import base64
import importlib.util
import json
import logging
import shutil
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

import httpx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.core.exceptions import AppError
from app.core.security import CredentialCipher
from app.integrations.base import (
    ImageRequest,
    LLMRequest,
    SearchRequest,
    StockMediaRequest,
    TTSRequest,
)
from app.integrations.image.providers import (
    ComfyUIImageProvider,
    GeminiImagenProvider,
    OpenAIImageProvider,
    PollinationsImageProvider,
    StubImageProvider,
)
from app.integrations.llm.providers import (
    GeminiLLMProvider,
    OllamaLLMProvider,
    OpenAICompatibleLLMProvider,
    OpenAILLMProvider,
    ProviderCallError,
    StubLLMProvider,
)
from app.integrations.search.providers import GoogleNewsRSSSearchProvider, StubSearchProvider
from app.integrations.stock.providers import (
    PexelsStockProvider,
    PixabayStockProvider,
    StubStockMediaProvider,
    WikimediaCommonsProvider,
)
from app.integrations.storage.providers import get_storage_provider
from app.integrations.tts.providers import (
    EdgeTTSProvider,
    ElevenLabsTTSProvider,
    OpenAITTSProvider,
    PiperTTSProvider,
    StubTTSProvider,
)
from app.integrations.video.providers import ComfyUIVideoProvider, StubVideoProvider, VeoVideoProvider
from app.modules.channels.models import ConnectedAccount
from app.modules.providers.models import ProviderConfig, ProviderUsage
from app.modules.providers.schemas import ProviderRegistry
from app.modules.providers.service import ensure_default_providers
from app.modules.users.audit_models import AuditLog


class BudgetPolicy(StrEnum):
    STOP = "STOP"
    PAUSE_FOR_APPROVAL = "PAUSE_FOR_APPROVAL"
    USE_APPROVED_FALLBACK = "USE_APPROVED_FALLBACK"
    WARN_ONLY = "WARN_ONLY"


logger = logging.getLogger(__name__)


def is_live_execution_enabled() -> bool:
    """Return True during live server execution and False in isolated automated tests."""
    return get_settings().app_env != "testing"


def parse_json_object(raw_text: str) -> dict[str, Any] | None:
    """Extract a JSON object cleanly from LLM output (tolerates markdown code fences)."""
    text = (raw_text or "").strip()
    if not text:
        return None
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    try:
        parsed = json.loads(text[start : end + 1])
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        return None


@dataclass
class BudgetContext:
    daily_limit_usd: float = 10.0
    per_job_limit_usd: float | None = None
    policy: BudgetPolicy = BudgetPolicy.STOP


@dataclass
class GatewayResult:
    provider_id: str
    result: Any
    used_fallback: bool = False
    ignored_unconfigured: list[str] | None = None
    warnings: list[str] | None = None


# Runtime overrides configured via dashboard/API without requiring server restart.
_RUNTIME_PROVIDER_KEYS: dict[str, str] = {}


def set_runtime_provider_key(provider_id: str, value: str) -> None:
    if value:
        _RUNTIME_PROVIDER_KEYS[provider_id] = value
    else:
        _RUNTIME_PROVIDER_KEYS.pop(provider_id, None)


def get_runtime_provider_key(provider_id: str) -> str:
    return _RUNTIME_PROVIDER_KEYS.get(provider_id, "")


async def sync_persisted_provider_keys(db: AsyncSession) -> None:
    """Hydrate in-memory runtime keys from AES-256-GCM encrypted DB provider configs."""
    rows = list((await db.scalars(select(ProviderConfig))).all())
    cipher = CredentialCipher()
    for cfg in rows:
        pid = cfg.provider_id
        if pid in _RUNTIME_PROVIDER_KEYS:
            continue
        enc_b64 = (cfg.capabilities or {}).get("encrypted_api_key")
        if not enc_b64:
            continue
        try:
            decrypted = cipher.decrypt(base64.b64decode(enc_b64))
            if decrypted:
                _RUNTIME_PROVIDER_KEYS[pid] = decrypted
        except Exception:
            continue


def _resolve_key(provider_id: str, settings: Settings) -> str:
    if provider_id in _RUNTIME_PROVIDER_KEYS:
        return _RUNTIME_PROVIDER_KEYS[provider_id]
    if provider_id in {"gemini_imagen", "veo_genai"} and "gemini_primary" in _RUNTIME_PROVIDER_KEYS:
        return _RUNTIME_PROVIDER_KEYS["gemini_primary"]
    if provider_id in {"openai_tts_fallback", "openai_image"} and "openai_fallback" in _RUNTIME_PROVIDER_KEYS:
        return _RUNTIME_PROVIDER_KEYS["openai_fallback"]
    mapping = {
        "gemini_primary": settings.gemini_api_key,
        "gemini_imagen": settings.gemini_api_key,
        "veo_genai": settings.gemini_api_key,
        "openai_fallback": settings.openai_api_key,
        "openai_tts_fallback": settings.openai_api_key,
        "openai_image": settings.openai_api_key,
        "groq_free": settings.groq_api_key,
        "openrouter_free": settings.openrouter_api_key,
        "elevenlabs_primary": settings.elevenlabs_api_key,
        "pexels_stock": settings.pexels_api_key,
        "pixabay_stock": settings.pixabay_api_key,
    }
    return mapping.get(provider_id, "")


def is_provider_configured(cfg: ProviderConfig, settings: Settings | None = None) -> tuple[bool, str]:
    """Check whether an enabled provider has the required API key, URL, or local binary."""
    s = settings or get_settings()
    pid = cfg.provider_id
    caps = cfg.capabilities or {}

    if not cfg.is_enabled:
        return False, "disabled by user"

    if pid.startswith("stub_"):
        return True, "stub ready"

    # Keyed cloud APIs (paid or free-tier)
    if pid in {
        "gemini_primary",
        "gemini_imagen",
        "veo_genai",
        "openai_fallback",
        "openai_tts_fallback",
        "openai_image",
        "groq_free",
        "openrouter_free",
        "elevenlabs_primary",
        "pexels_stock",
        "pixabay_stock",
    }:
        if _resolve_key(pid, s):
            return True, "API key configured"
        return False, "API key not provided (ignored)"

    # Local open-source services (Ollama / ComfyUI / Piper)
    if pid == "ollama_local":
        if s.enable_ollama or caps.get("configured") is True:
            return True, f"Ollama configured ({caps.get('base_url') or s.ollama_base_url})"
        return False, "Ollama not enabled (enable in Provider Registry if running locally)"

    if pid in {"comfyui_image", "comfyui_video"}:
        if s.enable_comfyui or caps.get("configured") is True:
            return True, f"ComfyUI configured ({caps.get('base_url') or s.comfyui_base_url})"
        return False, "ComfyUI not enabled (optional local/remote GPU)"

    if pid == "piper_tts_local":
        if (s.enable_piper_tts or caps.get("configured") is True) and shutil.which("piper"):
            return True, "Piper binary available"
        return False, "Piper TTS not installed/enabled"

    if pid == "edge_tts_free":
        if (
            shutil.which("edge-tts")
            or importlib.util.find_spec("edge_tts") is not None
            or caps.get("configured") is True
        ):
            return True, "Edge-TTS ready"
        return False, "edge-tts CLI not installed"

    # Zero-key free providers (Wikimedia Commons, Pollinations, Google News RSS)
    if caps.get("zero_key") or pid == "google_news_rss":
        return True, "zero-key endpoint ready"

    return True, "configured"


def build_default_registry() -> ProviderRegistry:
    """Build runtime ProviderRegistry wired from Settings and runtime keys."""
    settings = get_settings()
    reg = ProviderRegistry()

    # LLMs (Cloud + Free Tier + Local Open-Source)
    reg.register("llm", "gemini_primary", GeminiLLMProvider(api_key=_resolve_key("gemini_primary", settings)))
    reg.register(
        "llm", "openai_fallback", OpenAILLMProvider(api_key=_resolve_key("openai_fallback", settings))
    )
    reg.register(
        "llm",
        "ollama_local",
        OllamaLLMProvider(base_url=settings.ollama_base_url, model=settings.ollama_model),
    )
    reg.register(
        "llm",
        "groq_free",
        OpenAICompatibleLLMProvider(
            base_url="https://api.groq.com/openai/v1",
            api_key=_resolve_key("groq_free", settings),
            provider_id="groq_free",
            model="llama-3.3-70b-versatile",
        ),
    )
    reg.register(
        "llm",
        "openrouter_free",
        OpenAICompatibleLLMProvider(
            base_url="https://openrouter.ai/api/v1",
            api_key=_resolve_key("openrouter_free", settings),
            provider_id="openrouter_free",
            model="meta-llama/llama-3.3-70b-instruct:free",
        ),
    )
    reg.register("llm", "stub_llm", StubLLMProvider("stub_llm", "stub-v1"))

    # Search
    reg.register("search", "google_news_rss", GoogleNewsRSSSearchProvider())
    reg.register("search", "stub_search", StubSearchProvider())

    # TTS
    reg.register(
        "tts",
        "elevenlabs_primary",
        ElevenLabsTTSProvider(api_key=_resolve_key("elevenlabs_primary", settings)),
    )
    reg.register(
        "tts", "openai_tts_fallback", OpenAITTSProvider(api_key=_resolve_key("openai_tts_fallback", settings))
    )
    reg.register("tts", "edge_tts_free", EdgeTTSProvider())
    reg.register("tts", "piper_tts_local", PiperTTSProvider())
    reg.register("tts", "stub_tts", StubTTSProvider())

    # Image
    reg.register(
        "image", "gemini_imagen", GeminiImagenProvider(api_key=_resolve_key("gemini_imagen", settings))
    )
    reg.register("image", "openai_image", OpenAIImageProvider(api_key=_resolve_key("openai_image", settings)))
    reg.register("image", "pollinations_free", PollinationsImageProvider())
    reg.register("image", "comfyui_image", ComfyUIImageProvider(base_url=settings.comfyui_base_url))
    reg.register("image", "stub_image", StubImageProvider())

    # Stock
    reg.register("stock", "pexels_stock", PexelsStockProvider(api_key=_resolve_key("pexels_stock", settings)))
    reg.register(
        "stock", "pixabay_stock", PixabayStockProvider(api_key=_resolve_key("pixabay_stock", settings))
    )
    reg.register("stock", "wikimedia_commons", WikimediaCommonsProvider())
    reg.register("stock", "stub_stock", StubStockMediaProvider())

    # Video Gen
    reg.register("video", "veo_genai", VeoVideoProvider(api_key=_resolve_key("veo_genai", settings)))
    reg.register(
        "video",
        "comfyui_video",
        ComfyUIVideoProvider(
            base_url=settings.comfyui_base_url,
            unet_name=settings.comfyui_wan_unet,
            clip_name=settings.comfyui_wan_clip,
            vae_name=settings.comfyui_wan_vae,
            workflow_path=settings.comfyui_wan_workflow_path,
        ),
    )
    reg.register("video", "stub_video", StubVideoProvider())

    # Storage (Local fallback or MinIO S3 when connected)
    reg.register("storage", "local_storage", get_storage_provider())
    return reg


def _capabilities_match(provider_caps: dict[str, Any], required: dict[str, Any] | None) -> bool:
    if not required:
        return True
    for key, expected in required.items():
        if provider_caps.get(key) != expected:
            return False
    return True


async def _today_spend_usd(db: AsyncSession) -> float:
    start_of_day = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    total = await db.scalar(
        select(func.coalesce(func.sum(ProviderUsage.estimated_cost_usd), 0.0)).where(
            ProviderUsage.created_at >= start_of_day
        )
    )
    return float(total or 0.0)


async def _job_spend_usd(db: AsyncSession, content_job_id: UUID) -> float:
    total = await db.scalar(
        select(func.coalesce(func.sum(ProviderUsage.estimated_cost_usd), 0.0)).where(
            ProviderUsage.content_job_id == content_job_id
        )
    )
    return float(total or 0.0)


async def check_system_readiness(
    db: AsyncSession,
    *,
    workspace_id: UUID | None = None,
    channel_id: UUID | None = None,
    strict: bool = False,
) -> dict[str, Any]:
    """Pre-flight check across all capabilities so missing requirements surface as clear alerts."""
    await ensure_default_providers(db)
    settings = get_settings()
    configs = list((await db.scalars(select(ProviderConfig))).all())

    by_type: dict[str, dict[str, Any]] = {}
    for ptype in ("llm", "tts", "stock", "image", "video", "search"):
        active: list[str] = []
        ignored: list[str] = []
        for cfg in configs:
            if cfg.provider_type != ptype:
                continue
            ok, reason = is_provider_configured(cfg, settings)
            if ok:
                active.append(cfg.provider_id)
            else:
                ignored.append(f"{cfg.provider_id}: {reason}")
        by_type[ptype] = {
            "status": "READY" if active else "MISSING",
            "active_providers": active,
            "ignored_unconfigured": ignored,
        }

    alerts: list[dict[str, str]] = []

    if not by_type["llm"]["active_providers"]:
        alerts.append(
            {
                "severity": "error",
                "capability": "llm",
                "code": "MISSING_LLM_PROVIDER",
                "message": (
                    "No LLM provider active! Enable Ollama (local open-source) or add a free Groq/OpenRouter/"
                    "Gemini key in Provider Registry."
                ),
            }
        )

    if not by_type["tts"]["active_providers"]:
        alerts.append(
            {
                "severity": "error",
                "capability": "tts",
                "code": "MISSING_TTS_PROVIDER",
                "message": (
                    "No Voiceover (TTS) provider active! Install/enable edge-tts or Piper TTS, or add an "
                    "ElevenLabs/OpenAI key."
                ),
            }
        )

    if not by_type["stock"]["active_providers"] and not by_type["image"]["active_providers"]:
        alerts.append(
            {
                "severity": "error",
                "capability": "visuals",
                "code": "MISSING_VISUAL_PROVIDER",
                "message": "No Stock or Image provider active for scene visuals.",
            }
        )

    if not by_type["video"]["active_providers"]:
        alerts.append(
            {
                "severity": "warning",
                "capability": "video",
                "code": "NO_AI_VIDEO_PROVIDER",
                "message": (
                    "AI Video Gen is not configured; scenes will route to Stock Clips/Images or manual "
                    "Google Flow uploads."
                ),
            }
        )

    ffmpeg_available = bool(shutil.which("ffmpeg"))
    if not ffmpeg_available:
        alerts.append(
            {
                "severity": "warning",
                "capability": "renderer",
                "code": "FFMPEG_NOT_FOUND",
                "message": "FFmpeg binary not installed on PATH; renders will run in stub container mode.",
            }
        )

    connected_platforms: list[str] = []
    if workspace_id:
        stmt = select(ConnectedAccount).where(ConnectedAccount.workspace_id == workspace_id)
        if channel_id:
            stmt = stmt.where(ConnectedAccount.channel_id == channel_id)
        accounts = list((await db.scalars(stmt)).all())
        connected_platforms = sorted({a.platform for a in accounts if a.status == "CONNECTED"})
        if not connected_platforms:
            alerts.append(
                {
                    "severity": "warning",
                    "capability": "publishing",
                    "code": "NO_CONNECTED_SOCIAL_ACCOUNT",
                    "message": (
                        "No YouTube or Instagram account connected yet; "
                        "videos can produce & QA but not publish."
                    ),
                }
            )

    mandatory_errors = [a for a in alerts if a["severity"] == "error"]
    if strict and mandatory_errors:
        raise AppError(
            "MISSING_REQUIRED_CAPABILITY",
            "Required providers are missing for execution.",
            status_code=422,
            details={"alerts": mandatory_errors},
        )

    return {
        "overall_ready": len(mandatory_errors) == 0,
        "ffmpeg_available": ffmpeg_available,
        "connected_platforms": connected_platforms,
        "capabilities": by_type,
        "alerts": alerts,
    }


class ProviderGateway:
    """Routes provider calls ignoring unconfigured providers, enforcing budget & fallback."""

    def __init__(self, registry: ProviderRegistry | None = None, *, ignore_unconfigured: bool = True) -> None:
        self._custom_registry = registry is not None
        self.registry = registry or build_default_registry()
        self.ignore_unconfigured = ignore_unconfigured

    async def execute(
        self,
        db: AsyncSession,
        *,
        provider_type: str,
        operation: str,
        call_fn: Callable[[Any], Awaitable[Any]],
        preferred_provider_id: str | None = None,
        required_capabilities: dict[str, Any] | None = None,
        estimated_cost_usd: float = 0.0,
        budget: BudgetContext | None = None,
        content_job_id: UUID | None = None,
        agent_run_id: UUID | None = None,
    ) -> GatewayResult:
        await ensure_default_providers(db)
        if not self._custom_registry:
            await sync_persisted_provider_keys(db)
            self.registry = build_default_registry()
        settings = get_settings()
        configs = (
            await db.scalars(
                select(ProviderConfig).where(
                    ProviderConfig.provider_type == provider_type,
                    ProviderConfig.is_enabled.is_(True),
                )
            )
        ).all()

        eligible: list[ProviderConfig] = []
        ignored_unconfigured: list[str] = []
        for cfg in configs:
            if not _capabilities_match(cfg.capabilities, required_capabilities):
                continue
            if self.ignore_unconfigured:
                ok, reason = is_provider_configured(cfg, settings)
                # Always allow explicitly registered test adapters when not using default settings keys.
                if not ok and cfg.provider_id not in self.registry.list_types().get(provider_type, []):
                    ignored_unconfigured.append(f"{cfg.provider_id} ({reason})")
                    continue
                # If caller injected a custom stub/mock into registry with same ID, allow it;
                # otherwise ignore unconfigured default providers cleanly.
                if not ok:
                    try:
                        adapter_obj = self.registry.get(provider_type, cfg.provider_id)
                        if type(adapter_obj).__name__ in {
                            "GeminiLLMProvider",
                            "OpenAILLMProvider",
                            "OpenAICompatibleLLMProvider",
                            "ElevenLabsTTSProvider",
                            "OpenAITTSProvider",
                            "GeminiImagenProvider",
                            "OpenAIImageProvider",
                            "PexelsStockProvider",
                            "PixabayStockProvider",
                            "VeoVideoProvider",
                            "OllamaLLMProvider",
                            "ComfyUIImageProvider",
                            "ComfyUIVideoProvider",
                            "PiperTTSProvider",
                            "EdgeTTSProvider",
                        }:
                            ignored_unconfigured.append(f"{cfg.provider_id} ({reason})")
                            continue
                    except KeyError:
                        ignored_unconfigured.append(f"{cfg.provider_id} ({reason})")
                        continue
            eligible.append(cfg)

        if preferred_provider_id:
            eligible.sort(key=lambda c: (0 if c.provider_id == preferred_provider_id else 1, c.provider_id))
        else:
            eligible.sort(key=lambda c: c.provider_id)

        if not eligible:
            raise AppError(
                "NO_ELIGIBLE_PROVIDER",
                f"No configured & enabled '{provider_type}' provider available.",
                status_code=503,
                details={"ignored_unconfigured": ignored_unconfigured},
            )

        warnings: list[str] = []
        active_budget = budget or BudgetContext()
        daily_spent = await _today_spend_usd(db)
        job_spent = await _job_spend_usd(db, content_job_id) if content_job_id else 0.0

        daily_exceeded = (daily_spent + estimated_cost_usd) > active_budget.daily_limit_usd
        job_exceeded = (
            active_budget.per_job_limit_usd is not None
            and (job_spent + estimated_cost_usd) > active_budget.per_job_limit_usd
        )

        if daily_exceeded or job_exceeded:
            if active_budget.policy == BudgetPolicy.STOP:
                raise AppError(
                    "BUDGET_EXCEEDED_STOP",
                    "Configured budget threshold reached; operation stopped.",
                    status_code=402,
                    details={"daily_spent": daily_spent, "estimated_cost_usd": estimated_cost_usd},
                )
            if active_budget.policy == BudgetPolicy.PAUSE_FOR_APPROVAL:
                raise AppError(
                    "BUDGET_PAUSE_FOR_APPROVAL",
                    "Budget threshold reached; human approval required to continue.",
                    status_code=402,
                )
            if active_budget.policy == BudgetPolicy.USE_APPROVED_FALLBACK:
                fallbacks = [c for c in eligible if c.fallback_eligible]
                if len(fallbacks) > 1 and fallbacks[0].provider_id == eligible[0].provider_id:
                    eligible = fallbacks[1:]
                elif fallbacks:
                    eligible = fallbacks
                warnings.append("Budget threshold reached; routed to approved fallback provider.")
            elif active_budget.policy == BudgetPolicy.WARN_ONLY:
                warnings.append("Budget threshold exceeded; continuing under WARN_ONLY policy.")

        last_error: Exception | None = None
        for idx, cfg in enumerate(eligible):
            if idx > 0 and not cfg.fallback_eligible:
                continue
            try:
                adapter = (
                    self.registry.get(provider_type, cfg.provider_id)
                    if self._custom_registry
                    else _instantiate_live_adapter(cfg, settings, self.registry)
                )
            except KeyError:
                continue

            try:
                output = await call_fn(adapter)
                actual_cost = (
                    float(getattr(output, "estimated_cost_usd", 0.0))
                    if not isinstance(output, dict)
                    else float(output.get("estimated_cost_usd", estimated_cost_usd))
                )
                in_units = float(getattr(output, "input_tokens", 0)) if not isinstance(output, dict) else 1.0
                out_units = (
                    float(getattr(output, "output_tokens", 0)) if not isinstance(output, dict) else 1.0
                )

                db.add(
                    ProviderUsage(
                        content_job_id=content_job_id,
                        agent_run_id=agent_run_id,
                        provider_id=cfg.provider_id,
                        model_or_tier=cfg.model_or_version,
                        operation=operation,
                        input_units=in_units,
                        output_units=out_units,
                        estimated_cost_usd=estimated_cost_usd,
                        actual_cost_usd=actual_cost,
                    )
                )
                if idx > 0:
                    db.add(
                        AuditLog(
                            actor_type="system",
                            actor_id="provider_gateway",
                            action="provider.fallback_used",
                            resource_type="provider",
                            resource_id=cfg.provider_id,
                            details={
                                "provider_type": provider_type,
                                "operation": operation,
                                "primary_failed": eligible[0].provider_id,
                            },
                        )
                    )
                await db.commit()
                return GatewayResult(
                    provider_id=cfg.provider_id,
                    result=output,
                    used_fallback=(idx > 0),
                    ignored_unconfigured=ignored_unconfigured or None,
                    warnings=warnings or None,
                )
            except ProviderCallError as exc:
                last_error = exc
                if exc.category == "invalid_credentials":
                    raise AppError("PROVIDER_INVALID_CREDENTIALS", str(exc), status_code=401) from exc
                if exc.category == "rate_limit":
                    raise AppError("PROVIDER_RATE_LIMITED", str(exc), status_code=429) from exc
                continue

        raise AppError(
            "PROVIDER_EXECUTION_FAILED",
            f"All eligible '{provider_type}' providers failed: {last_error}",
            status_code=503,
        )


def _instantiate_live_adapter(cfg: ProviderConfig, settings: Settings, reg: ProviderRegistry) -> Any:
    """Resolve adapter instance honoring custom DB base_url/model overrides when present."""
    caps = cfg.capabilities or {}
    base_url = str(caps.get("base_url") or "").strip()
    pid = cfg.provider_id
    if pid == "ollama_local":
        return OllamaLLMProvider(
            base_url=base_url or settings.ollama_base_url,
            model=cfg.model_or_version,
        )
    if pid == "gemini_primary" and cfg.model_or_version:
        return GeminiLLMProvider(
            api_key=_resolve_key(pid, settings),
            model=cfg.model_or_version,
        )
    if pid == "comfyui_image" and base_url:
        return ComfyUIImageProvider(base_url=base_url)
    if pid == "comfyui_video":
        model_override = (cfg.model_or_version or "").strip()
        unet_name = (
            model_override
            if model_override.lower().endswith((".safetensors", ".gguf", ".ckpt", ".pt"))
            else str(caps.get("unet_name") or settings.comfyui_wan_unet)
        )
        return ComfyUIVideoProvider(
            base_url=base_url or settings.comfyui_base_url,
            unet_name=unet_name,
            clip_name=str(caps.get("clip_name") or settings.comfyui_wan_clip),
            vae_name=str(caps.get("vae_name") or settings.comfyui_wan_vae),
            workflow_template=(
                caps.get("workflow_template") if isinstance(caps.get("workflow_template"), dict) else None
            ),
            workflow_path=settings.comfyui_wan_workflow_path,
            timeout_sec=float(cfg.timeout_sec or 300),
        )
    return reg.get(cfg.provider_type, pid)


async def test_provider_live(
    db: AsyncSession,
    provider_id: str,
    *,
    registry: ProviderRegistry | None = None,
) -> dict[str, Any]:
    """Run a tiny live probe against a configured provider to verify key/endpoint health."""
    await ensure_default_providers(db)
    await sync_persisted_provider_keys(db)

    cfg = await db.scalar(select(ProviderConfig).where(ProviderConfig.provider_id == provider_id))
    if not cfg:
        raise AppError("PROVIDER_NOT_FOUND", f"Provider '{provider_id}' not found.", status_code=404)

    settings = get_settings()
    ok, config_msg = is_provider_configured(cfg, settings)
    if not ok:
        return {
            "provider_id": provider_id,
            "provider_type": cfg.provider_type,
            "ok": False,
            "status": "UNCONFIGURED",
            "latency_ms": 0.0,
            "detail": config_msg,
            "sample_preview": None,
        }

    reg = registry or build_default_registry()
    try:
        adapter = _instantiate_live_adapter(cfg, settings, reg)
    except KeyError:
        return {
            "provider_id": provider_id,
            "provider_type": cfg.provider_type,
            "ok": False,
            "status": "FAILED",
            "latency_ms": 0.0,
            "detail": f"No runtime adapter registered for '{provider_id}'.",
            "sample_preview": None,
        }

    started = time.perf_counter()
    try:
        ptype = cfg.provider_type
        preview: str | None = None
        if ptype == "llm":
            res = await adapter.generate(
                LLMRequest(
                    prompt="Reply with the word OK only.",
                    model=cfg.model_or_version,
                    max_tokens=16,
                    temperature=0.0,
                )
            )
            preview = (res.text or "").strip()[:120]
        elif ptype == "tts":
            if provider_id == "elevenlabs_primary":
                api_key = _resolve_key("elevenlabs_primary", settings)
                async with httpx.AsyncClient(timeout=15.0) as client:
                    resp = await client.get(
                        "https://api.elevenlabs.io/v1/user",
                        headers={"xi-api-key": api_key},
                    )
                if resp.status_code in (401, 403):
                    raise ProviderCallError(
                        "invalid_credentials", "ElevenLabs key rejected.", resp.status_code
                    )
                if resp.status_code >= 400:
                    raise ProviderCallError(
                        "invalid_response",
                        f"ElevenLabs returned {resp.status_code}: {resp.text[:200]}",
                        resp.status_code,
                    )
                tier = (resp.json().get("subscription") or {}).get("tier", "connected")
                preview = f"Subscription: {tier}"
            else:
                res = await adapter.synthesize(TTSRequest(text="Hello test audio.", voice_id="default"))
                audio_len = len(res.get("audio_bytes") or b"")
                if audio_len == 0:
                    raise ProviderCallError("invalid_response", "TTS returned empty audio bytes.")
                preview = f"Audio synthesized ({audio_len} bytes)"
        elif ptype == "image":
            res = await adapter.generate(
                ImageRequest(prompt="minimal blue sphere on white background", aspect_ratio="16:9")
            )
            img_len = len(res.get("image_bytes") or b"")
            pid_prompt = res.get("prompt_id")
            if img_len == 0 and not pid_prompt:
                raise ProviderCallError("invalid_response", "Image provider returned empty image.")
            preview = f"Image ready ({img_len} bytes)" if img_len else f"Prompt queued ({pid_prompt})"
        elif ptype == "stock":
            clips = await adapter.search_clips(
                StockMediaRequest(query="technology", aspect_ratio="16:9", limit=1)
            )
            preview = f"Found {len(clips)} clip(s)"
        elif ptype == "search":
            items = await adapter.search(SearchRequest(query="artificial intelligence", limit=2))
            preview = f"Found {len(items)} feed item(s)"
        elif ptype == "video":
            if provider_id == "veo_genai":
                api_key = _resolve_key("veo_genai", settings)
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{cfg.model_or_version}"
                async with httpx.AsyncClient(timeout=15.0) as client:
                    resp = await client.get(url, params={"key": api_key})
                if resp.status_code in (401, 403):
                    raise ProviderCallError(
                        "invalid_credentials", "Veo/Gemini key rejected.", resp.status_code
                    )
                if resp.status_code >= 400:
                    raise ProviderCallError(
                        "invalid_response",
                        f"Veo endpoint returned {resp.status_code}: {resp.text[:200]}",
                        resp.status_code,
                    )
                preview = f"Model verified: {cfg.model_or_version}"
            elif provider_id == "comfyui_video":
                base = str((cfg.capabilities or {}).get("base_url") or settings.comfyui_base_url).rstrip("/")
                async with httpx.AsyncClient(timeout=10.0) as client:
                    resp = await client.get(f"{base}/system_stats")
                if resp.status_code >= 400:
                    raise ProviderCallError("outage", f"ComfyUI error ({resp.status_code})", resp.status_code)
                is_json = resp.headers.get("content-type", "").startswith("application/json")
                stats_json = resp.json() if is_json else {}
                devices = stats_json.get("devices") if isinstance(stats_json, dict) else None
                if isinstance(devices, list) and devices and isinstance(devices[0], dict):
                    gpu_name = str(devices[0].get("name") or "GPU")
                    preview = f"ComfyUI online at {base} ({gpu_name})"
                else:
                    preview = f"ComfyUI online at {base}"
            else:
                preview = "Stub video ready"
        else:
            preview = "Configured"

        latency_ms = round((time.perf_counter() - started) * 1000.0, 1)
        return {
            "provider_id": provider_id,
            "provider_type": cfg.provider_type,
            "ok": True,
            "status": "WORKING",
            "latency_ms": latency_ms,
            "detail": f"Live test succeeded ({latency_ms} ms)",
            "sample_preview": preview,
        }
    except (ProviderCallError, AppError, httpx.HTTPError, Exception) as exc:
        latency_ms = round((time.perf_counter() - started) * 1000.0, 1)
        return {
            "provider_id": provider_id,
            "provider_type": cfg.provider_type,
            "ok": False,
            "status": "FAILED",
            "latency_ms": latency_ms,
            "detail": str(exc),
            "sample_preview": None,
        }


async def test_all_providers_live(
    db: AsyncSession,
    *,
    registry: ProviderRegistry | None = None,
) -> dict[str, Any]:
    """Live-test all currently configured (non-stub) providers sequentially or in parallel."""
    await ensure_default_providers(db)
    await sync_persisted_provider_keys(db)
    settings = get_settings()
    rows = list((await db.scalars(select(ProviderConfig))).all())

    targets = [
        r.provider_id
        for r in rows
        if not r.provider_id.startswith("stub_") and is_provider_configured(r, settings)[0]
    ]
    results = []
    for pid in targets:
        results.append(await test_provider_live(db, pid, registry=registry))
    working = sum(1 for r in results if r["ok"])
    return {
        "tested_count": len(results),
        "working_count": working,
        "failed_count": len(results) - working,
        "results": results,
    }


async def execute_live_or_none(
    db: AsyncSession,
    *,
    provider_type: str,
    operation: str,
    call_fn: Callable[[Any], Awaitable[Any]],
    content_job_id: UUID | None = None,
    force_live: bool = False,
    registry: ProviderRegistry | None = None,
) -> GatewayResult | None:
    """Execute via ProviderGateway when live mode is active; safely return None on fallback."""
    if not force_live and not is_live_execution_enabled():
        return None
    gateway = ProviderGateway(registry=registry, ignore_unconfigured=True)
    try:
        return await gateway.execute(
            db,
            provider_type=provider_type,
            operation=operation,
            call_fn=call_fn,
            content_job_id=content_job_id,
        )
    except Exception as exc:
        logger.warning(
            "Live gateway skipped for %s/%s (%s); using deterministic fallback.",
            provider_type,
            operation,
            exc,
        )
        return None
