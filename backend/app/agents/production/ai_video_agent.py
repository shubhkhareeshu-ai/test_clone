"""AI Video Gen Sub-Agent: generates custom motion clips (Veo / Flow API backend)."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import AgentContract, AgentExecutionContext, persist_media_asset
from app.integrations.base import VideoGenerationRequest
from app.integrations.video.providers import StubVideoProvider
from app.modules.production.models import Scene


class AIVideoGenAgent(AgentContract):
    agent_id = "ai_video_agent"
    agent_version = "1.0"

    def __init__(self, video_provider=None) -> None:
        self.video_provider = video_provider or StubVideoProvider("stub_video")

    async def execute(
        self,
        db: AsyncSession,
        task_input: dict[str, Any],
        execution_context: AgentExecutionContext,
    ) -> dict[str, Any]:
        aspect_ratio = str(task_input.get("aspect_ratio", "16:9"))
        scene_id = task_input.get("scene_id")
        max_clips = int(task_input.get("max_ai_clips_per_video", 5))

        if scene_id:
            scenes = list((await db.scalars(select(Scene).where(Scene.id == scene_id))).all())
        else:
            scenes = list(
                (
                    await db.scalars(
                        select(Scene)
                        .where(
                            Scene.content_job_id == execution_context.content_job_id,
                            Scene.media_type == "ai_video",
                        )
                        .order_by(Scene.scene_number.asc())
                        .limit(max_clips)
                    )
                ).all()
            )

        asset_ids: list[str] = []
        for scene in scenes:
            scene.status = "GENERATING"
            out = await self.video_provider.generate(
                VideoGenerationRequest(
                    prompt=scene.generation_prompt,
                    duration_sec=min(8, max(4, int(scene.estimated_duration_sec))),
                    aspect_ratio=aspect_ratio,
                )
            )
            asset = await persist_media_asset(
                db,
                ctx=execution_context,
                scene_id=scene.id,
                provider=out.get("provider_id", self.video_provider.provider_id),
                asset_type="ai_video_clip",
                filename=f"ai_clip_{scene.scene_number}.mp4",
                data=out.get("video_bytes", b"FTYP_AI_VIDEO_REF"),
                mime_type="video/mp4",
                duration_sec=float(out.get("duration_sec", 5.0)),
                prompt=scene.generation_prompt,
                reusable=False,
                metadata_json={"operation_id": out.get("operation_id"), "status": out.get("status")},
            )
            scene.selected_asset_id = asset.id
            scene.status = "VALIDATED"
            asset_ids.append(str(asset.id))

        await db.commit()
        return {"ai_video_asset_ids": asset_ids, "scenes_processed": len(scenes)}
