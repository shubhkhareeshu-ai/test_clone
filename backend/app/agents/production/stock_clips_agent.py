"""Stock Clips Sub-Agent: sources licensed B-roll while avoiding channel clip repetition."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import AgentContract, AgentExecutionContext, persist_media_asset
from app.integrations.base import StockMediaRequest
from app.integrations.stock.providers import StubStockMediaProvider
from app.modules.content.models import ContentJob
from app.modules.production.models import MediaAsset, Scene


class StockClipsAgent(AgentContract):
    agent_id = "stock_clips_agent"
    agent_version = "1.0"

    def __init__(self, stock_provider=None) -> None:
        self.stock_provider = stock_provider or StubStockMediaProvider("stub_stock")

    async def execute(
        self,
        db: AsyncSession,
        task_input: dict[str, Any],
        execution_context: AgentExecutionContext,
    ) -> dict[str, Any]:
        aspect_ratio = str(task_input.get("aspect_ratio", "16:9"))
        scene_id = task_input.get("scene_id")

        # Gather previously used stock clip external_ids on this channel for deduplication (PROD-16).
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
        for scene in scenes:
            scene.status = "GENERATING"
            candidates = await self.stock_provider.search_clips(
                StockMediaRequest(query=scene.generation_prompt[:80], aspect_ratio=aspect_ratio, limit=5)
            )
            chosen = next((c for c in candidates if c.get("external_id") not in used_ext_ids), None)
            if not chosen and candidates:
                chosen = candidates[0]
            if not chosen:
                scene.status = "FAILED"
                continue

            if chosen.get("external_id"):
                used_ext_ids.add(chosen["external_id"])

            asset = await persist_media_asset(
                db,
                ctx=execution_context,
                scene_id=scene.id,
                provider=chosen.get("provider_id", self.stock_provider.provider_id),
                asset_type="stock_clip",
                filename=f"stock_{scene.scene_number}.mp4",
                data=f"STOCK_REF:{chosen.get('url', '')}".encode(),
                mime_type="video/mp4",
                duration_sec=float(chosen.get("duration_sec", scene.estimated_duration_sec)),
                licence_type=str(chosen.get("licence", "Royalty-Free")),
                prompt=scene.generation_prompt,
                reusable=True,
                metadata_json={"external_id": chosen.get("external_id"), "source_url": chosen.get("url")},
            )
            scene.selected_asset_id = asset.id
            scene.status = "VALIDATED"
            asset_ids.append(str(asset.id))

        await db.commit()
        return {"stock_asset_ids": asset_ids, "scenes_processed": len(scenes)}
