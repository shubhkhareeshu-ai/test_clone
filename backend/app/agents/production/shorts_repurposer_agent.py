"""Shorts Repurposer Sub-Agent: extracts 2-4 vertical 9:16 Derived Shorts from a 5-min video."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import AgentContract, AgentExecutionContext
from app.agents.production.editing_agent import EditingAgent
from app.agents.production.packaging_agent import PackagingAgent
from app.agents.production.scene_planner import ScenePlanningAgent
from app.agents.production.viral_editing_guide_agent import ViralEditingGuideAgent
from app.agents.production.voiceover_agent import VoiceoverAgent
from app.core.exceptions import AppError
from app.modules.channels.models import Channel
from app.modules.content.models import ContentJob, ScriptVersion
from app.modules.production.models import MediaAsset, Scene


class ShortsRepurposerAgent(AgentContract):
    agent_id = "shorts_repurposer_agent"
    agent_version = "1.0"

    async def execute(
        self,
        db: AsyncSession,
        task_input: dict[str, Any],
        execution_context: AgentExecutionContext,
    ) -> dict[str, Any]:
        master = await db.scalar(select(ContentJob).where(ContentJob.id == execution_context.content_job_id))
        if not master:
            raise AppError("CONTENT_JOB_NOT_FOUND", "Master content job not found.", status_code=404)
        if master.stream_type != "longform_5m":
            return {"skipped": True, "reason": "Only 5-min longform jobs spawn derived shorts."}

        channel = await db.scalar(select(Channel).where(Channel.id == master.channel_id))
        sched = channel.schedule_config if channel else {}
        if not sched.get("auto_repurpose_derived_shorts", True):
            return {"skipped": True, "reason": "auto_repurpose_derived_shorts disabled on channel."}

        desired_count = min(4, max(2, int(task_input.get("count") or sched.get("derived_shorts_count", 3))))
        master_script = await db.scalar(
            select(ScriptVersion)
            .where(ScriptVersion.content_job_id == master.id)
            .order_by(ScriptVersion.version_number.desc())
            .limit(1)
        )
        sections = master_script.script_content.get("sections", []) if master_script else []
        if not sections:
            sections = [{"section": "highlight", "narration": master.title, "pattern_interrupt": True}]

        # Pick top segments (prioritize pattern_interrupt sections for highest viral hook potential).
        ranked_sections = sorted(
            sections,
            key=lambda s: 0 if s.get("pattern_interrupt") else 1,
        )[:desired_count]

        child_job_ids: list[str] = []
        master_assets = list(
            (await db.scalars(select(MediaAsset).where(MediaAsset.content_job_id == master.id))).all()
        )
        reusable_visuals = [
            a for a in master_assets if a.asset_type in {"image", "stock_clip", "ai_video_clip"}
        ]

        for idx, seg in enumerate(ranked_sections, start=1):
            short_title = f"{master.title[:70]} — Part {idx}"
            child = ContentJob(
                workspace_id=master.workspace_id,
                channel_id=master.channel_id,
                opportunity_id=master.opportunity_id,
                parent_job_id=master.id,
                brand_dna_version_id=master.brand_dna_version_id,
                strategy_version_id=master.strategy_version_id,
                stream_type="derived_short",
                input_mode=master.input_mode,
                user_concept_prompt=str(seg.get("narration", "")),
                title=short_title,
                format="9:16",
                target_duration_sec=40,
                status="SCRIPT_READY",
            )
            db.add(child)
            await db.flush()

            short_narration = str(seg.get("narration", master.title))
            child_script = ScriptVersion(
                content_job_id=child.id,
                research_dossier_id=master_script.research_dossier_id if master_script else None,
                version_number=1,
                storytelling_pattern="visual-first",
                hook=f"Clip #{idx}: {short_narration[:120]}",
                script_content={
                    "format": "9:16",
                    "stream_type": "derived_short",
                    "sections": [
                        {"section": "hook_banner", "narration": short_narration, "pattern_interrupt": True},
                        {
                            "section": "full_video_cta",
                            "narration": f"Watch the full 5-minute breakdown on {master.title[:50]}.",
                            "pattern_interrupt": False,
                        },
                    ],
                    "full_narration": short_narration,
                },
                claim_refs=master_script.claim_refs if master_script else [],
                originality_score=master_script.originality_score if master_script else 1.0,
                originality_passed=True,
                status="READY",
            )
            db.add(child_script)
            await db.flush()

            child_ctx = AgentExecutionContext(
                workspace_id=master.workspace_id,
                channel_id=master.channel_id,
                content_job_id=child.id,
                storage=execution_context.storage,
            )
            await ScenePlanningAgent().execute(db, {"max_ai_video_ratio": 0.0}, child_ctx)
            await VoiceoverAgent().execute(db, {}, child_ctx)

            # Reuse reframed master visual assets on child scenes so derived Shorts stay cost-efficient.
            child_scenes = list(
                (await db.scalars(select(Scene).where(Scene.content_job_id == child.id))).all()
            )
            for s_idx, sc in enumerate(child_scenes):
                if reusable_visuals:
                    ref_asset = reusable_visuals[s_idx % len(reusable_visuals)]
                    sc.selected_asset_id = ref_asset.id
                sc.status = "VALIDATED"
            await db.flush()

            await ViralEditingGuideAgent().execute(db, {}, child_ctx)
            await EditingAgent().execute(db, {}, child_ctx)
            await PackagingAgent().execute(db, {"seo_title": short_title}, child_ctx)
            child.status = "QA_PENDING"
            await db.commit()
            child_job_ids.append(str(child.id))

        return {"derived_short_job_ids": child_job_ids, "count": len(child_job_ids)}
