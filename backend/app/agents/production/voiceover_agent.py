"""Voiceover Sub-Agent: TTS narration + word-level timestamps."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import AgentContract, AgentExecutionContext, persist_media_asset
from app.integrations.base import TTSRequest
from app.integrations.tts.providers import StubTTSProvider
from app.modules.content.models import ScriptVersion


class VoiceoverAgent(AgentContract):
    agent_id = "voiceover_agent"
    agent_version = "1.0"

    def __init__(self, tts_provider=None) -> None:
        self.tts_provider = tts_provider or StubTTSProvider("stub_tts")

    async def execute(
        self,
        db: AsyncSession,
        task_input: dict[str, Any],
        execution_context: AgentExecutionContext,
    ) -> dict[str, Any]:
        script = await db.scalar(
            select(ScriptVersion)
            .where(ScriptVersion.content_job_id == execution_context.content_job_id)
            .order_by(ScriptVersion.version_number.desc())
            .limit(1)
        )
        narration = (
            script.script_content.get("full_narration")
            if script
            else str(task_input.get("narration", "Default narration."))
        )
        tts_out = await self.tts_provider.synthesize(
            TTSRequest(text=narration, voice_id=str(task_input.get("voice_id", "default")))
        )
        asset = await persist_media_asset(
            db,
            ctx=execution_context,
            scene_id=None,
            provider=tts_out.get("provider_id", self.tts_provider.provider_id),
            asset_type="voiceover",
            filename="master_voiceover.wav",
            data=tts_out["audio_bytes"],
            mime_type=tts_out.get("mime_type", "audio/wav"),
            duration_sec=float(tts_out.get("duration_sec", 5.0)),
            prompt=narration[:300],
            metadata_json={"word_timestamps": tts_out.get("word_timestamps", [])},
        )
        await db.commit()
        return {
            "voiceover_asset_id": str(asset.id),
            "duration_sec": asset.duration_sec,
            "word_timestamps": tts_out.get("word_timestamps", []),
        }
