"""Viral Editing Guide Sub-Agent: designs retention-focused EDL.json blueprint."""

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import AgentContract, AgentExecutionContext
from app.core.exceptions import AppError
from app.modules.content.models import ContentJob
from app.modules.production.models import MediaAsset, Scene, TimelineEdlVersion


class ViralEditingGuideAgent(AgentContract):
    agent_id = "viral_editing_guide_agent"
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

        scenes = list(
            (
                await db.scalars(
                    select(Scene).where(Scene.content_job_id == job.id).order_by(Scene.scene_number.asc())
                )
            ).all()
        )
        assets = {
            a.id: a
            for a in (await db.scalars(select(MediaAsset).where(MediaAsset.content_job_id == job.id))).all()
        }
        voiceover_asset = next((a for a in assets.values() if a.asset_type == "voiceover"), None)
        word_timestamps = voiceover_asset.metadata_json.get("word_timestamps", []) if voiceover_asset else []

        profile = "1920x1080" if job.format == "16:9" else "1080x1920"
        timeline_clips: list[dict[str, Any]] = []
        cursor_sec = 0.0

        for idx, scene in enumerate(scenes):
            dur = float(scene.estimated_duration_sec or 5.0)
            # Retention rule: opening hook cuts fast (1.5-2.5s pacing feel via sub-beats).
            sub_beats = 2 if (idx == 0 and dur >= 3.0) else 1
            beat_dur = round(dur / sub_beats, 2)
            asset = assets.get(scene.selected_asset_id) if scene.selected_asset_id else None

            for beat in range(sub_beats):
                start = round(cursor_sec, 2)
                end = round(cursor_sec + beat_dur, 2)
                motion = (
                    "zoompan_ken_burns"
                    if scene.media_type == "image"
                    else "zoom_punch"
                    if scene.is_hook_or_climax
                    else "steady_motion"
                )
                timeline_clips.append(
                    {
                        "scene_id": str(scene.id),
                        "scene_number": scene.scene_number,
                        "beat_index": beat + 1,
                        "asset_id": str(asset.id) if asset else None,
                        "object_key": asset.object_key if asset else None,
                        "media_type": scene.media_type,
                        "start_sec": start,
                        "end_sec": end,
                        "motion_effect": motion,
                        "transition": scene.transition if beat == 0 else "hard_cut",
                        "sfx_cue": "whoosh" if (idx == 0 or scene.transition == "whip_pan") else None,
                    }
                )
                cursor_sec = end

        edl_blueprint = {
            "schema_version": "1.0",
            "output_profile": profile,
            "aspect_ratio": job.format,
            "stream_type": job.stream_type,
            "total_duration_sec": round(cursor_sec, 2),
            "retention_rules": {
                "hook_cut_interval_sec": 2.0,
                "pattern_interrupt_interval_sec": 20.0,
                "loudness_target_lufs": -14.0,
                "bgm_ducking_db": -18.0,
            },
            "audio_mix": {
                "voiceover_asset_id": str(voiceover_asset.id) if voiceover_asset else None,
                "voiceover_object_key": voiceover_asset.object_key if voiceover_asset else None,
                "bgm_mood": "cinematic_tech_pulse",
            },
            "captions": {
                "format": "ass",
                "word_highlight": True,
                "font": "Inter-Bold",
                "primary_color": "&H00FFFFFF",
                "highlight_color": "&H0000D4FF",
                "position": "bottom_center" if job.format == "16:9" else "lower_third_safe",
            },
            "timeline_clips": timeline_clips,
        }

        max_ver = await db.scalar(
            select(func.coalesce(func.max(TimelineEdlVersion.version_number), 0)).where(
                TimelineEdlVersion.content_job_id == job.id
            )
        )
        edl = TimelineEdlVersion(
            content_job_id=job.id,
            version_number=int(max_ver or 0) + 1,
            edl_blueprint=edl_blueprint,
            word_timestamps=word_timestamps,
        )
        db.add(edl)
        await db.commit()
        await db.refresh(edl)

        return {
            "timeline_edl_version_id": str(edl.id),
            "version_number": edl.version_number,
            "clip_count": len(timeline_clips),
            "total_duration_sec": edl_blueprint["total_duration_sec"],
        }
