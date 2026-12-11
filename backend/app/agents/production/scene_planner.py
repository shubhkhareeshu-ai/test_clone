"""Scene Planning Agent: converts ScriptVersion into scenes with Hybrid Visual Budget routing."""

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import AgentContract, AgentExecutionContext
from app.core.exceptions import AppError
from app.modules.content.models import ContentJob, ScriptVersion
from app.modules.production.models import Scene, ScenePlan


class ScenePlanningAgent(AgentContract):
    agent_id = "scene_planning_agent"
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

        script = await db.scalar(
            select(ScriptVersion)
            .where(ScriptVersion.content_job_id == job.id)
            .order_by(ScriptVersion.version_number.desc())
            .limit(1)
        )
        if not script:
            raise AppError(
                "SCRIPT_REQUIRED", "Script version required before scene planning.", status_code=400
            )

        max_ai_ratio = float(task_input.get("max_ai_video_ratio", 0.25))
        sections = script.script_content.get("sections", [])
        if not sections:
            sections = [{"section": "main", "narration": script.hook, "pattern_interrupt": True}]

        max_ver = await db.scalar(
            select(func.coalesce(func.max(ScenePlan.version_number), 0)).where(
                ScenePlan.content_job_id == job.id
            )
        )
        plan = ScenePlan(
            content_job_id=job.id,
            script_version_id=script.id,
            version_number=int(max_ver or 0) + 1,
            hybrid_budget_policy={"max_ai_video_ratio": max_ai_ratio},
            status="READY",
        )
        db.add(plan)
        await db.flush()

        total_scenes = len(sections)
        ai_cap = max(1, int(round(total_scenes * max_ai_ratio)))
        ai_assigned = 0
        created_scenes: list[Scene] = []

        for idx, sec in enumerate(sections, start=1):
            narration = str(sec.get("narration", "")).strip()
            est_dur = max(3.0, round(len(narration.split()) * 0.42, 1))
            is_hero = idx == 1 or idx == total_scenes - 1
            if is_hero and ai_assigned < ai_cap:
                media_type = "ai_video"
                ai_assigned += 1
            elif idx % 2 == 0:
                media_type = "stock_clip"
            else:
                media_type = "image"

            scene = Scene(
                scene_plan_id=plan.id,
                content_job_id=job.id,
                scene_number=idx,
                narration_text=narration,
                estimated_duration_sec=est_dur,
                visual_description=f"Visual illustrating {sec.get('section', 'scene')}: {narration[:100]}",
                media_type=media_type,
                generation_prompt=f"{job.title} — {sec.get('section', 'scene')} cinematic visual",
                transition="whip_pan" if sec.get("pattern_interrupt") else "crossfade",
                sound_requirement="riser_whoosh" if idx == 1 else "subtle_bgm",
                is_hook_or_climax=is_hero,
                status="PLANNED",
            )
            db.add(scene)
            created_scenes.append(scene)

        job.status = "SCENE_PLANNING"
        await db.commit()
        for s in created_scenes:
            await db.refresh(s)

        return {
            "scene_plan_id": str(plan.id),
            "scene_ids": [str(s.id) for s in created_scenes],
            "total_scenes": len(created_scenes),
            "ai_video_scenes": ai_assigned,
        }
