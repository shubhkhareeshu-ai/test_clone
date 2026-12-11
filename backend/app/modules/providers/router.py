"""Provider registry, runtime configuration, readiness alerts, and usage API routes."""

import base64
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import WorkspaceContext, require_role
from app.config import get_settings
from app.core.database import get_db
from app.core.exceptions import AppError
from app.core.permissions import WorkspaceRole
from app.core.responses import success_response
from app.core.security import CredentialCipher
from app.modules.providers.gateway import (
    check_system_readiness,
    is_provider_configured,
    set_runtime_provider_key,
    sync_persisted_provider_keys,
    test_all_providers_live,
    test_provider_live,
)
from app.modules.providers.models import ProviderConfig, ProviderUsage
from app.modules.providers.schemas import ProviderConfigCreateRequest
from app.modules.providers.service import (
    ensure_default_providers,
    list_provider_configs,
    toggle_provider,
    upsert_provider_config,
)

router = APIRouter(prefix="/providers", tags=["Providers"])


class ToggleProviderRequest(BaseModel):
    is_enabled: bool


class ConfigureProviderRequest(BaseModel):
    api_key: str | None = None
    base_url: str | None = None
    model_or_version: str | None = Field(default=None, max_length=120)
    configured: bool | None = None
    is_enabled: bool | None = None


@router.get("")
async def get_providers(
    _: WorkspaceContext = Depends(require_role(WorkspaceRole.VIEWER)),
    db: AsyncSession = Depends(get_db),
):
    await sync_persisted_provider_keys(db)
    items = await list_provider_configs(db)
    settings = get_settings()
    orm_rows = {r.provider_id: r for r in (await db.scalars(select(ProviderConfig))).all()}
    enriched = []
    for item in items:
        data = item.model_dump(mode="json")
        cfg = orm_rows.get(item.provider_id)
        ok, status_msg = is_provider_configured(cfg, settings) if cfg else (False, "unknown")
        data["is_configured"] = ok
        data["configuration_status"] = status_msg
        enriched.append(data)
    return success_response(enriched)


@router.get("/readiness")
async def get_readiness(
    channel_id: UUID | None = Query(default=None),
    strict: bool = Query(default=False),
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.VIEWER)),
    db: AsyncSession = Depends(get_db),
):
    await sync_persisted_provider_keys(db)
    report = await check_system_readiness(
        db,
        workspace_id=ctx.workspace_id,
        channel_id=channel_id,
        strict=strict,
    )
    return success_response(report)


@router.post("", status_code=status.HTTP_201_CREATED)
async def post_provider(
    payload: ProviderConfigCreateRequest,
    _: WorkspaceContext = Depends(require_role(WorkspaceRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    item = await upsert_provider_config(db, payload)
    return success_response(item.model_dump(mode="json"))


@router.patch("/{provider_id}/toggle")
async def patch_toggle_provider(
    provider_id: str,
    payload: ToggleProviderRequest,
    _: WorkspaceContext = Depends(require_role(WorkspaceRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    item = await toggle_provider(db, provider_id, payload.is_enabled)
    return success_response(item.model_dump(mode="json"))


@router.patch("/{provider_id}/configure")
async def patch_configure_provider(
    provider_id: str,
    payload: ConfigureProviderRequest,
    _: WorkspaceContext = Depends(require_role(WorkspaceRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    await ensure_default_providers(db)
    cfg = await db.scalar(select(ProviderConfig).where(ProviderConfig.provider_id == provider_id))
    if not cfg:
        raise AppError("PROVIDER_NOT_FOUND", f"Provider '{provider_id}' not found.", status_code=404)

    caps = dict(cfg.capabilities or {})
    if payload.api_key is not None:
        clean_key = payload.api_key.strip()
        set_runtime_provider_key(provider_id, clean_key)
        if clean_key:
            enc = base64.b64encode(CredentialCipher().encrypt(clean_key)).decode("ascii")
            caps["encrypted_api_key"] = enc
            caps["has_api_key"] = True
        else:
            caps.pop("encrypted_api_key", None)
            caps["has_api_key"] = False
    if payload.base_url is not None:
        caps["base_url"] = payload.base_url.strip()
        caps["configured"] = bool(payload.base_url.strip())
    if payload.configured is not None:
        caps["configured"] = payload.configured
    cfg.capabilities = caps
    if payload.model_or_version is not None:
        cfg.model_or_version = payload.model_or_version
    if payload.is_enabled is not None:
        cfg.is_enabled = payload.is_enabled

    await db.commit()
    await db.refresh(cfg)
    ok, status_msg = is_provider_configured(cfg, get_settings())
    return success_response(
        {
            "provider_id": cfg.provider_id,
            "is_enabled": cfg.is_enabled,
            "is_configured": ok,
            "configuration_status": status_msg,
            "model_or_version": cfg.model_or_version,
        }
    )


@router.post("/test-all")
async def post_test_all_providers(
    _: WorkspaceContext = Depends(require_role(WorkspaceRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    summary = await test_all_providers_live(db)
    return success_response(summary)


@router.post("/{provider_id}/test")
async def post_test_provider(
    provider_id: str,
    _: WorkspaceContext = Depends(require_role(WorkspaceRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    result = await test_provider_live(db, provider_id)
    return success_response(result)


@router.get("/usage")
async def get_provider_usage(
    _: WorkspaceContext = Depends(require_role(WorkspaceRole.VIEWER)),
    db: AsyncSession = Depends(get_db),
):
    summary_rows = (
        await db.execute(
            select(
                ProviderUsage.provider_id,
                func.count(ProviderUsage.id).label("calls"),
                func.coalesce(func.sum(ProviderUsage.estimated_cost_usd), 0.0).label("estimated_usd"),
                func.coalesce(func.sum(ProviderUsage.actual_cost_usd), 0.0).label("actual_usd"),
            ).group_by(ProviderUsage.provider_id)
        )
    ).all()

    recent_rows = (
        await db.scalars(select(ProviderUsage).order_by(ProviderUsage.created_at.desc()).limit(25))
    ).all()

    return success_response(
        {
            "summary": [
                {
                    "provider_id": row.provider_id,
                    "calls": int(row.calls),
                    "estimated_cost_usd": round(float(row.estimated_usd), 6),
                    "actual_cost_usd": round(float(row.actual_usd), 6),
                }
                for row in summary_rows
            ],
            "recent": [
                {
                    "id": str(r.id),
                    "provider_id": r.provider_id,
                    "model_or_tier": r.model_or_tier,
                    "operation": r.operation,
                    "estimated_cost_usd": r.estimated_cost_usd,
                    "actual_cost_usd": r.actual_cost_usd,
                    "created_at": r.created_at.isoformat(),
                }
                for r in recent_rows
            ],
        }
    )
