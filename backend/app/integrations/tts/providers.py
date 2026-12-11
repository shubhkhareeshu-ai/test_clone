"""Text-to-Speech provider adapters (ElevenLabs, OpenAI TTS, Stub)."""

import asyncio
import importlib.util
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import httpx

from app.integrations.base import TTSRequest
from app.integrations.llm.providers import ProviderCallError


class StubTTSProvider:
    def __init__(self, provider_id: str = "stub_tts") -> None:
        self.provider_id = provider_id

    async def synthesize(self, request: TTSRequest) -> dict[str, Any]:
        words = request.text.split()
        duration_sec = max(1.0, len(words) * 0.4)
        return {
            "provider_id": self.provider_id,
            "audio_bytes": b"RIFF_STUB_WAV_DATA",
            "mime_type": "audio/wav",
            "duration_sec": duration_sec,
            "word_timestamps": [
                {"word": w, "start": round(i * 0.4, 2), "end": round((i + 1) * 0.4, 2)}
                for i, w in enumerate(words)
            ],
            "estimated_cost_usd": 0.0,
        }


class ElevenLabsTTSProvider:
    """ElevenLabs REST TTS adapter."""

    def __init__(
        self,
        *,
        api_key: str,
        provider_id: str = "elevenlabs_primary",
        model_id: str = "eleven_multilingual_v2",
        timeout_sec: float = 120.0,
    ) -> None:
        self.provider_id = provider_id
        self.model_id = model_id
        self._api_key = api_key
        self._timeout = timeout_sec

    async def synthesize(self, request: TTSRequest) -> dict[str, Any]:
        if not self._api_key:
            raise ProviderCallError("invalid_credentials", "ELEVENLABS_API_KEY is not configured.", 401)
        voice_id = request.voice_id if request.voice_id != "default" else "21m00Tcm4TlvDq8ikWAM"
        url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                resp = await client.post(
                    url,
                    headers={"xi-api-key": self._api_key, "Accept": "audio/mpeg"},
                    json={"text": request.text, "model_id": self.model_id},
                )
        except (httpx.TimeoutException, httpx.ConnectError) as exc:
            raise ProviderCallError("timeout", f"ElevenLabs TTS connection failed: {exc}") from exc

        if resp.status_code in (401, 403):
            raise ProviderCallError(
                "invalid_credentials", "ElevenLabs credentials rejected.", resp.status_code
            )
        if resp.status_code == 429:
            raise ProviderCallError("rate_limit", "ElevenLabs rate limit exceeded.", 429)
        if resp.status_code >= 500:
            raise ProviderCallError("outage", f"ElevenLabs outage ({resp.status_code}).", resp.status_code)
        if resp.status_code >= 400:
            raise ProviderCallError(
                "invalid_response",
                f"ElevenLabs error ({resp.status_code}): {resp.text[:250]}",
                resp.status_code,
            )

        char_count = len(request.text)
        return {
            "provider_id": self.provider_id,
            "audio_bytes": resp.content,
            "mime_type": "audio/mpeg",
            "duration_sec": max(1.0, len(request.text.split()) * 0.4),
            "word_timestamps": [],
            "estimated_cost_usd": round((char_count / 1000.0) * 0.18, 6),
        }


class OpenAITTSProvider:
    """OpenAI Audio Speech TTS adapter."""

    def __init__(
        self,
        *,
        api_key: str,
        provider_id: str = "openai_tts_fallback",
        model: str = "gpt-4o-mini-tts",
        timeout_sec: float = 120.0,
    ) -> None:
        self.provider_id = provider_id
        self.model = model
        self._api_key = api_key
        self._timeout = timeout_sec

    async def synthesize(self, request: TTSRequest) -> dict[str, Any]:
        if not self._api_key:
            raise ProviderCallError("invalid_credentials", "OPENAI_API_KEY is not configured.", 401)
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                resp = await client.post(
                    "https://api.openai.com/v1/audio/speech",
                    headers={"Authorization": f"Bearer {self._api_key}"},
                    json={
                        "model": self.model,
                        "input": request.text,
                        "voice": request.voice_id if request.voice_id != "default" else "alloy",
                    },
                )
        except (httpx.TimeoutException, httpx.ConnectError) as exc:
            raise ProviderCallError("timeout", f"OpenAI TTS connection failed: {exc}") from exc

        if resp.status_code in (401, 403):
            raise ProviderCallError(
                "invalid_credentials", "OpenAI TTS credentials rejected.", resp.status_code
            )
        if resp.status_code == 429:
            raise ProviderCallError("rate_limit", "OpenAI TTS rate limit exceeded.", 429)
        if resp.status_code >= 500:
            raise ProviderCallError("outage", f"OpenAI TTS outage ({resp.status_code}).", resp.status_code)
        if resp.status_code >= 400:
            raise ProviderCallError(
                "invalid_response",
                f"OpenAI TTS error ({resp.status_code}): {resp.text[:250]}",
                resp.status_code,
            )

        return {
            "provider_id": self.provider_id,
            "audio_bytes": resp.content,
            "mime_type": "audio/mpeg",
            "duration_sec": max(1.0, len(request.text.split()) * 0.4),
            "word_timestamps": [],
            "estimated_cost_usd": round((len(request.text) / 1000.0) * 0.015, 6),
        }


class EdgeTTSProvider:
    """Zero-cost neural TTS adapter via `edge-tts` CLI (supports Hindi, Hinglish, English)."""

    def __init__(
        self, provider_id: str = "edge_tts_free", default_voice: str = "en-IN-PrabhatNeural"
    ) -> None:
        self.provider_id = provider_id
        self.default_voice = default_voice

    async def synthesize(self, request: TTSRequest) -> dict[str, Any]:
        exe = shutil.which("edge-tts")
        if exe:
            cmd_prefix = [exe]
        elif importlib.util.find_spec("edge_tts") is not None:
            cmd_prefix = [sys.executable, "-m", "edge_tts"]
        else:
            raise ProviderCallError("outage", "edge-tts CLI is not installed (pip install edge-tts).")
        voice = request.voice_id if request.voice_id != "default" else self.default_voice
        with tempfile.TemporaryDirectory() as tmpdir:
            out_path = Path(tmpdir) / "voice.mp3"
            proc = await asyncio.to_thread(
                subprocess.run,
                [*cmd_prefix, "--voice", voice, "--text", request.text, "--write-media", str(out_path)],
                capture_output=True,
                check=False,
            )
            if proc.returncode != 0 or not out_path.exists():
                raise ProviderCallError("outage", f"edge-tts synthesis failed: {proc.stderr.decode()[:200]}")
            audio_bytes = out_path.read_bytes()
        words = request.text.split()
        return {
            "provider_id": self.provider_id,
            "audio_bytes": audio_bytes,
            "mime_type": "audio/mpeg",
            "duration_sec": max(1.0, len(words) * 0.4),
            "word_timestamps": [
                {"word": w, "start": round(i * 0.4, 2), "end": round((i + 1) * 0.4, 2)}
                for i, w in enumerate(words)
            ],
            "estimated_cost_usd": 0.0,
        }


class PiperTTSProvider:
    """100% offline open-source neural TTS via Piper ONNX binary ($0 cost, fast on CPU/ARM64)."""

    def __init__(self, *, model_path: str = "", provider_id: str = "piper_tts_local") -> None:
        self.provider_id = provider_id
        self.model_path = model_path

    async def synthesize(self, request: TTSRequest) -> dict[str, Any]:
        exe = shutil.which("piper")
        if not exe or not self.model_path:
            raise ProviderCallError("outage", "Piper binary or ONNX model path not configured.")
        with tempfile.TemporaryDirectory() as tmpdir:
            out_path = Path(tmpdir) / "piper.wav"
            proc = subprocess.run(
                [exe, "--model", self.model_path, "--output_file", str(out_path)],
                input=request.text.encode(),
                capture_output=True,
                check=False,
            )
            if proc.returncode != 0 or not out_path.exists():
                raise ProviderCallError("outage", "Piper TTS execution failed.")
            audio_bytes = out_path.read_bytes()
        words = request.text.split()
        return {
            "provider_id": self.provider_id,
            "audio_bytes": audio_bytes,
            "mime_type": "audio/wav",
            "duration_sec": max(1.0, len(words) * 0.4),
            "word_timestamps": [],
            "estimated_cost_usd": 0.0,
        }
