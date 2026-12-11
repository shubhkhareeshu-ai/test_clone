"""Image generation provider adapters (Gemini Imagen, OpenAI Image, Stub)."""

import base64
from typing import Any

import httpx

from app.integrations.base import ImageRequest
from app.integrations.llm.providers import ProviderCallError


class StubImageProvider:
    def __init__(self, provider_id: str = "stub_image") -> None:
        self.provider_id = provider_id

    async def generate(self, request: ImageRequest) -> dict[str, Any]:
        # 1x1 transparent PNG bytes for clean offline pipeline testing
        png_1x1 = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII="
        )
        return {
            "provider_id": self.provider_id,
            "image_bytes": png_1x1,
            "mime_type": "image/png",
            "aspect_ratio": request.aspect_ratio,
            "estimated_cost_usd": 0.0,
        }


class GeminiImagenProvider:
    """Google Imagen REST API image generation provider."""

    def __init__(
        self,
        *,
        api_key: str,
        provider_id: str = "gemini_imagen",
        model: str = "imagen-3.0-generate-002",
        timeout_sec: float = 90.0,
    ) -> None:
        self.provider_id = provider_id
        self.model = model
        self._api_key = api_key
        self._timeout = timeout_sec

    async def generate(self, request: ImageRequest) -> dict[str, Any]:
        if not self._api_key:
            raise ProviderCallError("invalid_credentials", "GEMINI_API_KEY is not configured.", 401)
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:predict"
        body = {
            "instances": [{"prompt": request.prompt}],
            "parameters": {"sampleCount": 1, "aspectRatio": request.aspect_ratio},
        }
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                resp = await client.post(url, params={"key": self._api_key}, json=body)
        except (httpx.TimeoutException, httpx.ConnectError) as exc:
            raise ProviderCallError("timeout", f"Imagen connection failed: {exc}") from exc

        if resp.status_code in (401, 403):
            raise ProviderCallError("invalid_credentials", "Imagen credentials rejected.", resp.status_code)
        if resp.status_code == 429:
            raise ProviderCallError("rate_limit", "Imagen rate limit exceeded.", 429)
        if resp.status_code >= 500:
            raise ProviderCallError("outage", f"Imagen outage ({resp.status_code}).", resp.status_code)
        if resp.status_code >= 400:
            raise ProviderCallError(
                "invalid_response",
                f"Imagen API error ({resp.status_code}): {resp.text[:250]}",
                resp.status_code,
            )

        preds = resp.json().get("predictions") or []
        b64_img = preds[0].get("bytesBase64Encoded", "") if preds else ""
        return {
            "provider_id": self.provider_id,
            "image_bytes": base64.b64decode(b64_img) if b64_img else b"",
            "mime_type": "image/png",
            "aspect_ratio": request.aspect_ratio,
            "estimated_cost_usd": 0.03,
        }


class OpenAIImageProvider:
    """OpenAI gpt-image-1 image generation adapter."""

    def __init__(
        self,
        *,
        api_key: str,
        provider_id: str = "openai_image",
        model: str = "gpt-image-1",
        timeout_sec: float = 90.0,
    ) -> None:
        self.provider_id = provider_id
        self.model = model
        self._api_key = api_key
        self._timeout = timeout_sec

    async def generate(self, request: ImageRequest) -> dict[str, Any]:
        if not self._api_key:
            raise ProviderCallError("invalid_credentials", "OPENAI_API_KEY is not configured.", 401)
        size = "1536x1024" if request.aspect_ratio == "16:9" else "1024x1536"
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                resp = await client.post(
                    "https://api.openai.com/v1/images/generations",
                    headers={"Authorization": f"Bearer {self._api_key}"},
                    json={"model": self.model, "prompt": request.prompt, "size": size},
                )
        except httpx.TimeoutException as exc:
            raise ProviderCallError("timeout", "OpenAI image request timed out.") from exc

        if resp.status_code in (401, 403):
            raise ProviderCallError(
                "invalid_credentials", "OpenAI image credentials rejected.", resp.status_code
            )
        if resp.status_code == 429:
            raise ProviderCallError("rate_limit", "OpenAI image rate limit exceeded.", 429)
        if resp.status_code >= 500:
            raise ProviderCallError("outage", f"OpenAI image outage ({resp.status_code}).", resp.status_code)
        if resp.status_code >= 400:
            raise ProviderCallError(
                "invalid_response",
                f"OpenAI image error ({resp.status_code}): {resp.text[:250]}",
                resp.status_code,
            )

        b64_img = resp.json()["data"][0]["b64_json"]
        return {
            "provider_id": self.provider_id,
            "image_bytes": base64.b64decode(b64_img),
            "mime_type": "image/png",
            "aspect_ratio": request.aspect_ratio,
            "estimated_cost_usd": 0.04,
        }


class ComfyUIImageProvider:
    """Open-source ComfyUI Image generation adapter (local or remote Kaggle/Colab Flux/SDXL)."""

    def __init__(
        self,
        *,
        base_url: str = "http://127.0.0.1:8188",
        provider_id: str = "comfyui_image",
        timeout_sec: float = 120.0,
    ) -> None:
        self.provider_id = provider_id
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout_sec

    async def generate(self, request: ImageRequest) -> dict[str, Any]:
        workflow = {
            "prompt": {
                "1": {"class_type": "CLIPTextEncode", "inputs": {"text": request.prompt}},
            }
        }
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                resp = await client.post(f"{self._base_url}/prompt", json=workflow)
        except (httpx.TimeoutException, httpx.ConnectError) as exc:
            raise ProviderCallError("outage", f"ComfyUI unreachable at {self._base_url}: {exc}") from exc

        if resp.status_code >= 500:
            raise ProviderCallError("outage", f"ComfyUI error ({resp.status_code}).", resp.status_code)
        if resp.status_code >= 400:
            raise ProviderCallError(
                "invalid_response",
                f"ComfyUI rejected prompt ({resp.status_code}): {resp.text[:250]}",
                resp.status_code,
            )

        return {
            "provider_id": self.provider_id,
            "prompt_id": resp.json().get("prompt_id", ""),
            "image_bytes": b"",
            "mime_type": "image/png",
            "aspect_ratio": request.aspect_ratio,
            "estimated_cost_usd": 0.0,
        }


class PollinationsImageProvider:
    """Zero-key free Flux/SDXL image generation endpoint ($0 cost, no GPU needed)."""

    def __init__(self, provider_id: str = "pollinations_free", timeout_sec: float = 45.0) -> None:
        self.provider_id = provider_id
        self._timeout = timeout_sec

    async def generate(self, request: ImageRequest) -> dict[str, Any]:
        from urllib.parse import quote

        w, h = (1280, 720) if request.aspect_ratio == "16:9" else (720, 1280)
        url = f"https://image.pollinations.ai/prompt/{quote(request.prompt)}?width={w}&height={h}&nologo=true"
        try:
            async with httpx.AsyncClient(timeout=self._timeout, follow_redirects=True) as client:
                resp = await client.get(url)
        except (httpx.TimeoutException, httpx.ConnectError) as exc:
            raise ProviderCallError("outage", f"Pollinations unreachable: {exc}") from exc

        if resp.status_code >= 500:
            raise ProviderCallError("outage", f"Pollinations error ({resp.status_code}).", resp.status_code)
        if resp.status_code >= 400:
            raise ProviderCallError(
                "invalid_response",
                f"Pollinations returned {resp.status_code}: {resp.text[:250]}",
                resp.status_code,
            )

        return {
            "provider_id": self.provider_id,
            "image_bytes": resp.content,
            "mime_type": "image/png",
            "aspect_ratio": request.aspect_ratio,
            "estimated_cost_usd": 0.0,
        }
