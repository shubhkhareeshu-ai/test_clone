"""Base AgentContract and shared asset persistence helpers (TECH_ARCHITECTURE Section 7.2)."""

import hashlib
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.integrations.storage.providers import StorageBackend
from app.modules.production.models import MediaAsset


@dataclass
class AgentExecutionContext:
    workspace_id: UUID
    channel_id: UUID
    content_job_id: UUID
    storage: StorageBackend


class AgentContract:
    """Base contract implemented by every specialized agent."""

    agent_id: str = "base_agent"
    agent_version: str = "1.0"

    async def execute(
        self,
        db: AsyncSession,
        task_input: dict[str, Any],
        execution_context: AgentExecutionContext,
    ) -> dict[str, Any]:
        raise NotImplementedError


async def persist_media_asset(
    db: AsyncSession,
    *,
    ctx: AgentExecutionContext,
    scene_id: UUID | None,
    provider: str,
    asset_type: str,
    filename: str,
    data: bytes,
    mime_type: str,
    duration_sec: float = 0.0,
    licence_type: str = "Generated / Commercial",
    prompt: str = "",
    reusable: bool = False,
    metadata_json: dict[str, Any] | None = None,
) -> MediaAsset:
    """Store binary artifact in object storage and persist provenance metadata."""
    key = await ctx.storage.put_object(
        f"jobs/{ctx.content_job_id}/{asset_type}/{filename}",
        data,
        content_type=mime_type,
    )
    checksum = hashlib.sha256(data).hexdigest()
    asset = MediaAsset(
        content_job_id=ctx.content_job_id,
        scene_id=scene_id,
        provider=provider,
        asset_type=asset_type,
        object_key=key,
        mime_type=mime_type,
        checksum=checksum,
        duration_sec=duration_sec,
        licence_type=licence_type,
        rights_status="VALIDATED",
        prompt=prompt,
        reusable=reusable,
        metadata_json=metadata_json or {},
    )
    db.add(asset)
    await db.flush()
    return asset
