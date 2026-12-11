"""Stock Clips Sub-Agent: sources licensed B-roll via ProviderGateway with channel deduplication."""

from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import AgentContract, AgentExecutionContext, persist_media_asset
from app.integrations.base import StockMediaRequest
from app.integrations.stock.providers import StubStockMediaProvider
from app.modules.content.models import ContentJob
from app.modules.production.models import MediaAsset, Scene
from app.modules.providers.gateway import execute_live_or_none, is_live_execution_enabled


async def _download_video_bytes(url: str) -> bytes | None:
    """Download real MP4 bytes when given a direct video URL (ignores HTML/placeholder URLs)."""
    if not url or not url.startswith("http") or "example.com" in url:
        return None
    try:
        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
            resp = await client.get(url)
        if resp.status_code >= 400:
            return None
        ctype = resp.headers.get("content-type", "").lower()
        if ctype and ("html" in ctype or "json" in ctype or "xml" in ctype):
            return None
        return resp.content if len(resp.content) > 1024 else None
    except Exception:
        return None


class StockClipsAgent(AgentContract):
    agent_id = "stock_clips_agent"
    agent_version = "1.0"

    def __init__(self, stock_provider=None) -> None:
        self._explicit_provider = stock_provider is not None
        self.stock_provider = stock_provider or StubStockMediaProvider("stub_stock")

    async def execute(
        self,
        db: AsyncSession,
        task_input: dict[str, Any],
        execution_context: AgentExecutionContext,
    ) -> dict[str, Any]:
        aspect_ratio = str(task_input.get("aspect_ratio", "16:9"))
        scene_id = task_input.get("scene_id")

        recent_assets = (
            await db.scalars(
                select(MediaAsset)
                .join(ContentJob, ContentJob.id == MediaAsset.content_job_id)
                .where(
                    ContentJob.channel_id == execution_context.channel_id,
                    MediaAsset.asset_type == "stock_clip",
                )
                .limit(50)
            )
        ).all()
        used_ext_ids = {a.metadata_json.get("external_id") for a in recent_assets if a.metadata_json}

        if scene_id:
            scenes = list((await db.scalars(select(Scene).where(Scene.id == scene_id))).all())
        else:
            scenes = list(
                (
                    await db.scalars(
                        select(Scene).where(
                            Scene.content_job_id == execution_context.content_job_id,
                            Scene.media_type == "stock_clip",
                        )
                    )
                ).all()
            )

        asset_ids: list[str] = []
        live_mode = is_live_execution_enabled() or bool(task_input.get("force_live"))

        for scene in scenes:
            scene.status = "GENERATING"
            req = StockMediaRequest(query=scene.generation_prompt[:80], aspect_ratio=aspect_ratio, limit=5)
            candidates: list[dict[str, Any]] | None = None
            if not self._explicit_provider:
                gw_res = await execute_live_or_none(
                    db,
                    provider_type="stock",
                    operation="stock_clip_search",
                    call_fn=lambda p, r=req: p.search_clips(r),
                    content_job_id=execution_context.content_job_id,
                    force_live=bool(task_input.get("force_live")),
                )
                if gw_res and isinstance(gw_res.result, list) and gw_res.result:
                    candidates = gw_res.result

            if candidates is None:
                candidates = await self.stock_provider.search_clips(req)

            chosen = next((c for c in candidates if c.get("external_id") not in used_ext_ids), None)
            if not chosen and candidates:
                chosen = candidates[0]
            if not chosen:
                scene.status = "FAILED"
                continue

            if chosen.get("external_id"):
                used_ext_ids.add(chosen["external_id"])

            source_url = str(chosen.get("url", ""))
            video_bytes = (await _download_video_bytes(source_url)) if live_mode else None
            payload_bytes = video_bytes or f"STOCK_REF:{source_url}".encode()

            asset = await persist_media_asset(
                db,
                ctx=execution_context,
                scene_id=scene.id,
                provider=chosen.get("provider_id", self.stock_provider.provider_id),
                asset_type="stock_clip",
                filename=f"stock_{scene.scene_number}.mp4",
                data=payload_bytes,
                mime_type="video/mp4",
                duration_sec=float(chosen.get("duration_sec", scene.estimated_duration_sec)),
                licence_type=str(chosen.get("licence", "Royalty-Free")),
                prompt=scene.generation_prompt,
                reusable=True,
                metadata_json={
                    "external_id": chosen.get("external_id"),
                    "source_url": source_url,
                    "downloaded_binary": bool(video_bytes),
                },
            )
            scene.selected_asset_id = asset.id
            scene.status = "VALIDATED"
            asset_ids.append(str(asset.id))

        await db.commit()
        return {"stock_asset_ids": asset_ids, "scenes_processed": len(scenes)}
