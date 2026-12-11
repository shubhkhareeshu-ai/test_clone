"""AI Video Generation provider adapters (Google Veo / Flow API backend + Stub)."""

from typing import Any

import httpx

from app.integrations.base import VideoGenerationRequest
from app.integrations.llm.providers import ProviderCallError


class StubVideoProvider:
    def __init__(self, provider_id: str = "stub_video") -> None:
        self.provider_id = provider_id

    async def generate(self, request: VideoGenerationRequest) -> dict[str, Any]:
        return {
            "provider_id": self.provider_id,
            "operation_id": f"stub-op-{abs(hash(request.prompt)) % 100000}",
            "status": "COMPLETED",
            "duration_sec": request.duration_sec,
            "aspect_ratio": request.aspect_ratio,
            "video_bytes": b"FTYP_STUB_MP4",
            "estimated_cost_usd": round(request.duration_sec * 0.05, 4),
        }


class VeoVideoProvider:
    """Google Gemini / Veo long-running video generation adapter (async job submission + polling)."""

    def __init__(
        self,
        *,
        api_key: str,
        provider_id: str = "veo_genai",
        model: str = "veo-2.0-generate-001",
        timeout_sec: float = 60.0,
    ) -> None:
        self.provider_id = provider_id
        self.model = model
        self._api_key = api_key
        self._timeout = timeout_sec

    async def generate(self, request: VideoGenerationRequest) -> dict[str, Any]:
        if not self._api_key:
            raise ProviderCallError("invalid_credentials", "GEMINI_API_KEY is not configured for Veo.", 401)
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:predictLongRunning"
        body = {
            "instances": [{"prompt": request.prompt}],
            "parameters": {
                "aspectRatio": request.aspect_ratio,
                "durationSeconds": request.duration_sec,
            },
        }
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                resp = await client.post(url, params={"key": self._api_key}, json=body)
        except httpx.TimeoutException as exc:
            raise ProviderCallError("timeout", "Veo submission timed out.") from exc

        if resp.status_code in (401, 403):
            raise ProviderCallError("invalid_credentials", "Veo credentials rejected.", resp.status_code)
        if resp.status_code == 429:
            raise ProviderCallError("rate_limit", "Veo rate limit exceeded.", 429)
        if resp.status_code >= 500:
            raise ProviderCallError("outage", f"Veo upstream error ({resp.status_code}).", resp.status_code)

        op_name = resp.json().get("name", "")
        return {
            "provider_id": self.provider_id,
            "operation_id": op_name,
            "status": "SUBMITTED",
            "duration_sec": request.duration_sec,
            "aspect_ratio": request.aspect_ratio,
            "estimated_cost_usd": round(request.duration_sec * 0.05, 4),
        }

    async def poll_operation(self, operation_name: str) -> dict[str, Any]:
        if not self._api_key:
            raise ProviderCallError("invalid_credentials", "GEMINI_API_KEY missing for Veo poll.", 401)
        url = f"https://generativelanguage.googleapis.com/v1beta/{operation_name}"
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            resp = await client.get(url, params={"key": self._api_key})
        if resp.status_code >= 500:
            raise ProviderCallError("outage", f"Veo poll error ({resp.status_code}).", resp.status_code)
        return resp.json()


class ComfyUIVideoProvider:
    """Open-source ComfyUI Video adapter for Wan 2.1 / LTX-Video (local or remote Colab/Kaggle GPU)."""

    def __init__(
        self,
        *,
        base_url: str = "http://127.0.0.1:8188",
        provider_id: str = "comfyui_video",
        timeout_sec: float = 120.0,
    ) -> None:
        self.provider_id = provider_id
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout_sec

    async def generate(self, request: VideoGenerationRequest) -> dict[str, Any]:
        workflow = {
            "prompt": {
                "1": {
                    "class_type": "Wan21TextToVideo",
                    "inputs": {
                        "prompt": request.prompt,
                        "duration_sec": request.duration_sec,
                        "aspect_ratio": request.aspect_ratio,
                    },
                }
            }
        }
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                resp = await client.post(f"{self._base_url}/prompt", json=workflow)
        except (httpx.TimeoutException, httpx.ConnectError) as exc:
            raise ProviderCallError(
                "outage", f"ComfyUI video server unreachable at {self._base_url}: {exc}"
            ) from exc

        if resp.status_code >= 500:
            raise ProviderCallError("outage", f"ComfyUI video error ({resp.status_code}).", resp.status_code)

        return {
            "provider_id": self.provider_id,
            "operation_id": resp.json().get("prompt_id", ""),
            "status": "SUBMITTED",
            "duration_sec": request.duration_sec,
            "aspect_ratio": request.aspect_ratio,
            "estimated_cost_usd": 0.0,
        }
