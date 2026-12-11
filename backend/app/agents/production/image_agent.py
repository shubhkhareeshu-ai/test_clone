"""Image Sub-Agent: generates custom scene images and thumbnail base art."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import AgentContract, AgentExecutionContext, persist_media_asset
from app.integrations.base import ImageRequest
from app.integrations.image.providers import StubImageProvider
from app.modules.production.models import Scene


class ImageAgent(AgentContract):
    agent_id = "image_agent"
    agent_version = "1.0"

    def __init__(self, image_provider=None) -> None:
        self.image_provider = image_provider or StubImageProvider("stub_image")

    async def execute(
        self,
        db: AsyncSession,
        task_input: dict[str, Any],
        execution_context: AgentExecutionContext,
    ) -> dict[str, Any]:
        aspect_ratio = str(task_input.get("aspect_ratio", "16:9"))
        scene_id = task_input.get("scene_id")

        if scene_id:
            scenes = list((await db.scalars(select(Scene).where(Scene.id == scene_id))).all())
        else:
            scenes = list(
                (
                    await db.scalars(
                        select(Scene).where(
                            Scene.content_job_id == execution_context.content_job_id,
                            Scene.media_type == "image",
                        )
                    )
                ).all()
            )

        asset_ids: list[str] = []
        for scene in scenes:
            scene.status = "GENERATING"
            out = await self.image_provider.generate(
                ImageRequest(prompt=scene.generation_prompt, aspect_ratio=aspect_ratio)
            )
            asset = await persist_media_asset(
                db,
                ctx=execution_context,
                scene_id=scene.id,
                provider=out.get("provider_id", self.image_provider.provider_id),
                asset_type="image",
                filename=f"scene_{scene.scene_number}.png",
                data=out["image_bytes"],
                mime_type=out.get("mime_type", "image/png"),
                duration_sec=scene.estimated_duration_sec,
                prompt=scene.generation_prompt,
                reusable=True,
                metadata_json={"aspect_ratio": aspect_ratio},
            )
            scene.selected_asset_id = asset.id
            scene.status = "VALIDATED"
            asset_ids.append(str(asset.id))

        await db.commit()
        return {"image_asset_ids": asset_ids, "scenes_processed": len(scenes)}
