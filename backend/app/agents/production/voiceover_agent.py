"""Voiceover Sub-Agent: TTS narration + word-level timestamps via ProviderGateway."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import AgentContract, AgentExecutionContext, persist_media_asset
from app.integrations.base import TTSRequest
from app.integrations.tts.providers import StubTTSProvider
from app.modules.content.models import ScriptVersion
from app.modules.providers.gateway import execute_live_or_none


def _estimate_word_timestamps(text: str, duration_sec: float) -> list[dict[str, Any]]:
    words = [w for w in text.split() if w.strip()]
    if not words:
        return []
    step = max(0.15, duration_sec / len(words))
    return [
        {"word": w, "start": round(i * step, 2), "end": round((i + 1) * step, 2)}
        for i, w in enumerate(words)
    ]


class VoiceoverAgent(AgentContract):
    agent_id = "voiceover_agent"
    agent_version = "1.0"

    def __init__(self, tts_provider=None) -> None:
        self._explicit_provider = tts_provider is not None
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
        req = TTSRequest(text=narration, voice_id=str(task_input.get("voice_id", "default")))

        tts_out: dict[str, Any] | None = None
        if not self._explicit_provider:
            gw_res = await execute_live_or_none(
                db,
                provider_type="tts",
                operation="voiceover_synthesis",
                call_fn=lambda p: p.synthesize(req),
                content_job_id=execution_context.content_job_id,
                force_live=bool(task_input.get("force_live")),
            )
            if gw_res and isinstance(gw_res.result, dict):
                tts_out = gw_res.result

        if tts_out is None:
            tts_out = await self.tts_provider.synthesize(req)

        duration_sec = float(tts_out.get("duration_sec", 5.0))
        word_timestamps = tts_out.get("word_timestamps") or _estimate_word_timestamps(narration, duration_sec)
        mime_type = str(tts_out.get("mime_type", "audio/wav"))
        ext = "mp3" if "mpeg" in mime_type or "mp3" in mime_type else "wav"

        asset = await persist_media_asset(
            db,
            ctx=execution_context,
            scene_id=None,
            provider=tts_out.get("provider_id", self.tts_provider.provider_id),
            asset_type="voiceover",
            filename=f"master_voiceover.{ext}",
            data=tts_out["audio_bytes"],
            mime_type=mime_type,
            duration_sec=duration_sec,
            prompt=narration[:300],
            metadata_json={"word_timestamps": word_timestamps},
        )
        await db.commit()
        return {
            "voiceover_asset_id": str(asset.id),
            "duration_sec": asset.duration_sec,
            "word_timestamps": word_timestamps,
        }
