"""Media Production Supervisor coordinating all 8 sub-agents and scene-level regeneration."""

from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import AgentContract, AgentExecutionContext
from app.agents.production.ai_video_agent import AIVideoGenAgent
from app.agents.production.editing_agent import EditingAgent
from app.agents.production.image_agent import ImageAgent
from app.agents.production.packaging_agent import PackagingAgent
from app.agents.production.scene_planner import ScenePlanningAgent
from app.agents.production.shorts_repurposer_agent import ShortsRepurposerAgent
from app.agents.production.stock_clips_agent import StockClipsAgent
from app.agents.production.viral_editing_guide_agent import ViralEditingGuideAgent
from app.agents.production.voiceover_agent import VoiceoverAgent
from app.core.exceptions import AppError
from app.integrations.storage.providers import get_storage_provider
from app.modules.approvals.service import invalidate_approvals_for_job
from app.modules.content.models import ContentJob
from app.modules.production.models import MediaAsset, Scene


class MediaProductionSupervisor(AgentContract):
    agent_id = "media_production_supervisor"
    agent_version = "1.0"

    async def execute(
        self,
        db: AsyncSession,
        task_input: dict[str, Any],
        execution_context: AgentExecutionContext,
    ) -> dict[str, Any]:
        job = await db.scalar(select(ContentJob).where(ContentJob.id == execution_context.content_job_id))
        if not job:
            raise AppError("CONTENT_JOB_NOT_FOUND", "Content job not found.", status_code=404)

        aspect = job.format
        scene_plan_out = await ScenePlanningAgent().execute(db, task_input, execution_context)
        vo_out = await VoiceoverAgent().execute(db, task_input, execution_context)
        img_out = await ImageAgent().execute(db, {"aspect_ratio": aspect}, execution_context)
        stock_out = await StockClipsAgent().execute(db, {"aspect_ratio": aspect}, execution_context)
        ai_vid_out = await AIVideoGenAgent().execute(db, {"aspect_ratio": aspect}, execution_context)

        edl_out = await ViralEditingGuideAgent().execute(db, task_input, execution_context)
        render_out = await EditingAgent().execute(db, task_input, execution_context)
        pkg_out = await PackagingAgent().execute(db, task_input, execution_context)

        derived_out: dict[str, Any] = {"skipped": True}
        if job.stream_type == "longform_5m" and task_input.get("repurpose_shorts", True):
            derived_out = await ShortsRepurposerAgent().execute(db, task_input, execution_context)

        job.status = "QA_PENDING"
        await db.commit()

        return {
            "scene_plan": scene_plan_out,
            "voiceover": vo_out,
            "images": img_out,
            "stock_clips": stock_out,
            "ai_videos": ai_vid_out,
            "edl": edl_out,
            "render": render_out,
            "packaging": pkg_out,
            "derived_shorts": derived_out,
        }


async def run_full_production(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    content_job_id: UUID,
    repurpose_shorts: bool = True,
    max_ai_video_ratio: float = 0.25,
) -> dict[str, Any]:
    job = await db.scalar(
        select(ContentJob).where(
            ContentJob.id == content_job_id,
            ContentJob.workspace_id == workspace_id,
        )
    )
    if not job:
        raise AppError("CONTENT_JOB_NOT_FOUND", "Content job not found.", status_code=404)

    ctx = AgentExecutionContext(
        workspace_id=workspace_id,
        channel_id=job.channel_id,
        content_job_id=job.id,
        storage=get_storage_provider(),
    )
    return await MediaProductionSupervisor().execute(
        db,
        {"repurpose_shorts": repurpose_shorts, "max_ai_video_ratio": max_ai_video_ratio},
        ctx,
    )


async def regenerate_single_scene(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    scene_id: UUID,
    new_prompt: str | None = None,
) -> Scene:
    """Regenerate one scene's asset without modifying unrelated scenes (PROD-08/09)."""
    scene = await db.scalar(select(Scene).where(Scene.id == scene_id))
    if not scene:
        raise AppError("SCENE_NOT_FOUND", "Scene not found.", status_code=404)

    job = await db.scalar(
        select(ContentJob).where(
            ContentJob.id == scene.content_job_id,
            ContentJob.workspace_id == workspace_id,
        )
    )
    if not job:
        raise AppError("SCENE_NOT_FOUND", "Scene not found in workspace.", status_code=404)

    scene.status = "REGENERATION_REQUESTED"
    if new_prompt:
        scene.generation_prompt = new_prompt
    await db.flush()

    ctx = AgentExecutionContext(
        workspace_id=workspace_id,
        channel_id=job.channel_id,
        content_job_id=job.id,
        storage=get_storage_provider(),
    )
    task_input = {"scene_id": scene.id, "aspect_ratio": job.format}
    if scene.media_type == "ai_video":
        await AIVideoGenAgent().execute(db, task_input, ctx)
    elif scene.media_type == "stock_clip":
        await StockClipsAgent().execute(db, task_input, ctx)
    else:
        await ImageAgent().execute(db, task_input, ctx)

    await invalidate_approvals_for_job(db, job.id, reason="Scene regenerated")
    job.status = "QA_PENDING"
    await db.commit()
    await db.refresh(scene)
    return scene


async def swap_scene_asset(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    scene_id: UUID,
    asset_id: UUID,
) -> Scene:
    scene = await db.scalar(select(Scene).where(Scene.id == scene_id))
    if not scene:
        raise AppError("SCENE_NOT_FOUND", "Scene not found.", status_code=404)
    job = await db.scalar(
        select(ContentJob).where(
            ContentJob.id == scene.content_job_id,
            ContentJob.workspace_id == workspace_id,
        )
    )
    if not job:
        raise AppError("SCENE_NOT_FOUND", "Scene not found in workspace.", status_code=404)

    asset = await db.scalar(select(MediaAsset).where(MediaAsset.id == asset_id))
    if not asset:
        raise AppError("ASSET_NOT_FOUND", "Media asset not found.", status_code=404)

    scene.selected_asset_id = asset.id
    scene.status = "VALIDATED"
    await invalidate_approvals_for_job(db, job.id, reason="Scene asset swapped")
    job.status = "QA_PENDING"
    await db.commit()
    await db.refresh(scene)
    return scene
