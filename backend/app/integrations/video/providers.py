"""AI Video Generation provider adapters (ComfyUI Wan 2.1, Google Veo, Stub)."""

import asyncio
import copy
import json
import random
import time
import uuid
from pathlib import Path
from typing import Any

import httpx

from app.integrations.base import VideoGenerationRequest
from app.integrations.llm.providers import ProviderCallError

_DEFAULT_NEGATIVE_PROMPT = (
    "Overexposure, static, blurred details, subtitles, watermark, worst quality, low quality, ugly, deformed"
)
_VIDEO_EXTENSIONS = (".mp4", ".webm", ".mkv", ".mov", ".gif", ".webp")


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
    """Open-source ComfyUI Video adapter for Wan 2.1 / LTX-Video (local NVIDIA GPU or remote server)."""

    def __init__(
        self,
        *,
        base_url: str = "http://127.0.0.1:8188",
        provider_id: str = "comfyui_video",
        unet_name: str = "wan2.1_t2v_1.3B_bf16.safetensors",
        clip_name: str = "umt5_xxl_fp8_e4m3fn_scaled.safetensors",
        vae_name: str = "wan_2.1_vae.safetensors",
        workflow_template: dict[str, Any] | None = None,
        workflow_path: str = "",
        timeout_sec: float = 300.0,
        poll_interval_sec: float = 2.0,
    ) -> None:
        self.provider_id = provider_id
        self._base_url = base_url.rstrip("/")
        self._unet_name = unet_name
        self._clip_name = clip_name
        self._vae_name = vae_name
        self._workflow_template = workflow_template
        self._workflow_path = workflow_path
        self._timeout = timeout_sec
        self._poll_interval_sec = poll_interval_sec

    @staticmethod
    def _resolve_dimensions(aspect_ratio: str) -> tuple[int, int]:
        if aspect_ratio == "9:16":
            return 480, 832
        if aspect_ratio == "1:1":
            return 640, 640
        return 832, 480

    @staticmethod
    def _resolve_frame_count(duration_sec: float, fps: int = 16) -> int:
        # Wan 2.1 expects frame counts of the form (4 * k + 1).
        clamped_sec = max(2.0, min(5.0, float(duration_sec)))
        k = max(8, min(20, round((clamped_sec * fps) / 4.0)))
        return k * 4 + 1

    def _load_custom_template(self) -> dict[str, Any] | None:
        if isinstance(self._workflow_template, dict) and self._workflow_template:
            return copy.deepcopy(self._workflow_template)
        if self._workflow_path:
            path = Path(self._workflow_path)
            if path.is_file():
                try:
                    loaded = json.loads(path.read_text(encoding="utf-8"))
                    if isinstance(loaded, dict) and loaded:
                        return loaded
                except (OSError, json.JSONDecodeError) as exc:
                    raise ProviderCallError(
                        "invalid_response",
                        f"Failed to load ComfyUI workflow template '{path}': {exc}",
                    ) from exc
        return None

    @classmethod
    def _substitute_placeholders(cls, obj: Any, values: dict[str, Any]) -> Any:
        if isinstance(obj, dict):
            return {k: cls._substitute_placeholders(v, values) for k, v in obj.items()}
        if isinstance(obj, list):
            return [cls._substitute_placeholders(item, values) for item in obj]
        if isinstance(obj, str):
            if obj in values:
                return values[obj]
            out = obj
            for token, replacement in values.items():
                if token in out:
                    out = out.replace(token, str(replacement))
            return out
        return obj

    def build_workflow(self, request: VideoGenerationRequest, *, seed: int | None = None) -> dict[str, Any]:
        """Build a ComfyUI API prompt graph for Wan 2.1 text-to-video generation."""
        width, height = self._resolve_dimensions(request.aspect_ratio)
        length = self._resolve_frame_count(request.duration_sec)
        actual_seed = seed if seed is not None else random.randint(1, 2**31 - 1)
        client_id = uuid.uuid4().hex

        custom = self._load_custom_template()
        if custom is not None:
            graph = custom.get("prompt", custom) if isinstance(custom.get("prompt"), dict) else custom
            substituted = self._substitute_placeholders(
                graph,
                {
                    "{{PROMPT}}": request.prompt,
                    "{{NEGATIVE_PROMPT}}": _DEFAULT_NEGATIVE_PROMPT,
                    "{{WIDTH}}": width,
                    "{{HEIGHT}}": height,
                    "{{LENGTH}}": length,
                    "{{SEED}}": actual_seed,
                    "{{FPS}}": 16,
                },
            )
            return {"prompt": substituted, "client_id": client_id}

        graph = {
            "1": {
                "class_type": "UNETLoader",
                "inputs": {"unet_name": self._unet_name, "weight_dtype": "default"},
            },
            "2": {
                "class_type": "CLIPLoader",
                "inputs": {"clip_name": self._clip_name, "type": "wan"},
            },
            "3": {
                "class_type": "VAELoader",
                "inputs": {"vae_name": self._vae_name},
            },
            "4": {
                "class_type": "CLIPTextEncode",
                "inputs": {"text": request.prompt, "clip": ["2", 0]},
            },
            "5": {
                "class_type": "CLIPTextEncode",
                "inputs": {"text": _DEFAULT_NEGATIVE_PROMPT, "clip": ["2", 0]},
            },
            "6": {
                "class_type": "EmptyHunyuanLatentVideo",
                "inputs": {"width": width, "height": height, "length": length, "batch_size": 1},
            },
            "7": {
                "class_type": "ModelSamplingSD3",
                "inputs": {"model": ["1", 0], "shift": 8.0},
            },
            "8": {
                "class_type": "KSampler",
                "inputs": {
                    "model": ["7", 0],
                    "positive": ["4", 0],
                    "negative": ["5", 0],
                    "latent_image": ["6", 0],
                    "seed": actual_seed,
                    "steps": 20,
                    "cfg": 6.0,
                    "sampler_name": "uni_pc",
                    "scheduler": "simple",
                    "denoise": 1.0,
                },
            },
            "9": {
                "class_type": "VAEDecode",
                "inputs": {"samples": ["8", 0], "vae": ["3", 0]},
            },
            "10": {
                "class_type": "CreateVideo",
                "inputs": {"images": ["9", 0], "fps": 16.0},
            },
            "11": {
                "class_type": "SaveVideo",
                "inputs": {
                    "video": ["10", 0],
                    "filename_prefix": "ai_studio/wan21",
                    "format": "auto",
                    "codec": "auto",
                },
            },
        }
        return {"prompt": graph, "client_id": client_id}

    @staticmethod
    def _extract_output_media(history_entry: dict[str, Any]) -> dict[str, str] | None:
        outputs = history_entry.get("outputs") or {}
        fallback_item: dict[str, str] | None = None
        for node_output in outputs.values():
            if not isinstance(node_output, dict):
                continue
            for media_key in ("videos", "gifs", "images"):
                items = node_output.get(media_key)
                if not isinstance(items, list):
                    continue
                for item in items:
                    if not isinstance(item, dict) or not item.get("filename"):
                        continue
                    candidate = {
                        "filename": str(item["filename"]),
                        "subfolder": str(item.get("subfolder", "")),
                        "type": str(item.get("type", "output")),
                    }
                    if candidate["filename"].lower().endswith(_VIDEO_EXTENSIONS):
                        return candidate
                    if fallback_item is None:
                        fallback_item = candidate
        return fallback_item

    @staticmethod
    def _extract_error_message(history_entry: dict[str, Any]) -> str:
        status_info = history_entry.get("status") or {}
        messages = status_info.get("messages") or []
        for msg in reversed(messages):
            if isinstance(msg, list) and len(msg) >= 2 and msg[0] == "execution_error":
                payload = msg[1] if isinstance(msg[1], dict) else {}
                exc_msg = payload.get("exception_message") or payload.get("node_type")
                if exc_msg:
                    return str(exc_msg).strip()
        return "ComfyUI workflow execution failed."

    async def _poll_until_complete(self, client: httpx.AsyncClient, prompt_id: str) -> dict[str, str]:
        deadline = time.monotonic() + self._timeout
        while time.monotonic() < deadline:
            try:
                hist_resp = await client.get(f"{self._base_url}/history/{prompt_id}")
            except (httpx.TimeoutException, httpx.ConnectError) as exc:
                raise ProviderCallError("outage", f"Lost connection to ComfyUI while polling: {exc}") from exc

            if hist_resp.status_code >= 500:
                raise ProviderCallError(
                    "outage", f"ComfyUI /history error ({hist_resp.status_code}).", hist_resp.status_code
                )

            if hist_resp.status_code == 200:
                hist_data = hist_resp.json()
                entry = hist_data.get(prompt_id) if isinstance(hist_data, dict) else None
                if isinstance(entry, dict):
                    status_info = entry.get("status") or {}
                    if status_info.get("status_str") == "error":
                        raise ProviderCallError("outage", self._extract_error_message(entry))
                    media = self._extract_output_media(entry)
                    if media is not None:
                        return media
                    if status_info.get("completed") is True:
                        raise ProviderCallError(
                            "invalid_response",
                            f"ComfyUI job '{prompt_id}' finished without video outputs.",
                        )

            await asyncio.sleep(self._poll_interval_sec)

        raise ProviderCallError(
            "timeout",
            f"ComfyUI Wan 2.1 generation timed out after {self._timeout}s (prompt_id={prompt_id}).",
        )

    async def generate(self, request: VideoGenerationRequest) -> dict[str, Any]:
        workflow = self.build_workflow(request)
        http_timeout = min(60.0, self._timeout)
        try:
            async with httpx.AsyncClient(timeout=http_timeout) as client:
                resp = await client.post(f"{self._base_url}/prompt", json=workflow)
                if resp.status_code >= 500:
                    raise ProviderCallError(
                        "outage", f"ComfyUI video error ({resp.status_code}).", resp.status_code
                    )
                if resp.status_code >= 400:
                    raise ProviderCallError(
                        "invalid_response",
                        f"ComfyUI rejected Wan 2.1 workflow ({resp.status_code}): {resp.text[:350]}",
                        resp.status_code,
                    )

                prompt_id = str((resp.json() or {}).get("prompt_id") or "")
                if not prompt_id:
                    raise ProviderCallError("invalid_response", "ComfyUI /prompt did not return a prompt_id.")

                media_item = await self._poll_until_complete(client, prompt_id)
                view_resp = await client.get(f"{self._base_url}/view", params=media_item)
                if view_resp.status_code >= 400 or not view_resp.content:
                    raise ProviderCallError(
                        "outage",
                        f"Failed to download rendered Wan 2.1 video ({view_resp.status_code}).",
                        view_resp.status_code,
                    )
        except ProviderCallError:
            raise
        except (httpx.TimeoutException, httpx.ConnectError) as exc:
            raise ProviderCallError(
                "outage", f"ComfyUI video server unreachable at {self._base_url}: {exc}"
            ) from exc

        return {
            "provider_id": self.provider_id,
            "operation_id": prompt_id,
            "status": "COMPLETED",
            "filename": media_item["filename"],
            "duration_sec": request.duration_sec,
            "aspect_ratio": request.aspect_ratio,
            "video_bytes": view_resp.content,
            "estimated_cost_usd": 0.0,
        }
