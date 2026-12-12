"""Verification tests for open-source providers, ignore-unconfigured routing, and readiness alerts."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.integrations.base import (
    ImageProvider,
    LLMProvider,
    LLMRequest,
    StockMediaProvider,
    TTSProvider,
    VideoGenerationRequest,
    VideoProvider,
)
from app.integrations.image.providers import ComfyUIImageProvider, PollinationsImageProvider
from app.integrations.llm.providers import OllamaLLMProvider, OpenAICompatibleLLMProvider, StubLLMProvider
from app.integrations.stock.providers import PixabayStockProvider, WikimediaCommonsProvider
from app.integrations.tts.providers import EdgeTTSProvider, PiperTTSProvider
from app.integrations.video.providers import ComfyUIVideoProvider
from app.modules.providers.gateway import ProviderGateway, set_runtime_provider_key
from app.modules.providers.schemas import ProviderRegistry


async def _auth_headers(client, email: str = "oss@example.com") -> dict[str, str]:
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Open Source Operator",
            "workspace_name": "OSS Studio",
        },
    )
    assert resp.status_code == 201
    data = resp.json()["data"]
    return {
        "Authorization": f"Bearer {data['access_token']}",
        "X-Workspace-ID": data["workspaces"][0]["id"],
    }


def test_opensource_adapters_satisfy_protocols():
    assert isinstance(OllamaLLMProvider(), LLMProvider)
    assert isinstance(
        OpenAICompatibleLLMProvider(
            base_url="https://api.groq.com/openai/v1",
            api_key="",
            provider_id="groq_free",
            model="llama-3.3-70b-versatile",
        ),
        LLMProvider,
    )
    assert isinstance(EdgeTTSProvider(), TTSProvider)
    assert isinstance(PiperTTSProvider(), TTSProvider)
    assert isinstance(PixabayStockProvider(api_key=""), StockMediaProvider)
    assert isinstance(WikimediaCommonsProvider(), StockMediaProvider)
    assert isinstance(ComfyUIImageProvider(), ImageProvider)
    assert isinstance(PollinationsImageProvider(), ImageProvider)
    assert isinstance(ComfyUIVideoProvider(), VideoProvider)


async def test_ignore_unconfigured_and_runtime_provider_selection(client, db_session: AsyncSession):
    headers = await _auth_headers(client, "select@example.com")

    # Ensure clean runtime keys.
    set_runtime_provider_key("groq_free", "")

    # Configure ONLY ollama_local; leave Gemini/OpenAI/Groq/OpenRouter unconfigured.
    cfg_resp = await client.patch(
        "/api/v1/providers/ollama_local/configure",
        headers=headers,
        json={"base_url": "http://localhost:11434", "configured": True},
    )
    assert cfg_resp.status_code == 200
    assert cfg_resp.json()["data"]["is_configured"] is True

    reg = ProviderRegistry()
    # Unconfigured real classes should be ignored; active configured ollama_local is selected.
    reg.register("llm", "ollama_local", StubLLMProvider("ollama_local", "qwen2.5:3b"))
    gateway = ProviderGateway(registry=reg, ignore_unconfigured=True)

    res = await gateway.execute(
        db_session,
        provider_type="llm",
        operation="script_gen",
        call_fn=lambda p: p.generate(LLMRequest(prompt="Write 5-min AI script")),
    )
    assert res.provider_id == "ollama_local"
    assert res.ignored_unconfigured is not None
    assert any("openai_fallback" in item for item in res.ignored_unconfigured)


async def test_readiness_alerts_strict_mode_and_manual_flow_clip_upload(client):
    headers = await _auth_headers(client, "ready@example.com")

    # Strict readiness without configured LLM/TTS alerts with 422 MISSING_REQUIRED_CAPABILITY.
    strict_err = await client.get("/api/v1/providers/readiness?strict=true", headers=headers)
    assert strict_err.status_code == 422
    assert strict_err.json()["error"]["code"] == "MISSING_REQUIRED_CAPABILITY"

    # Non-strict readiness returns structured missing alerts.
    soft = (await client.get("/api/v1/providers/readiness", headers=headers)).json()["data"]
    assert soft["overall_ready"] is False
    codes = {a["code"] for a in soft["alerts"]}
    assert "MISSING_LLM_PROVIDER" in codes
    assert soft["capabilities"]["stock"]["status"] == "READY"  # wikimedia_commons zero-key
    assert soft["capabilities"]["image"]["status"] == "READY"  # pollinations_free zero-key

    # Configure free open-source LLM + TTS -> mandatory capabilities turn READY!
    await client.patch(
        "/api/v1/providers/groq_free/configure",
        headers=headers,
        json={"api_key": "gsk_demo_free_key", "configured": True},
    )
    await client.patch(
        "/api/v1/providers/edge_tts_free/configure",
        headers=headers,
        json={"configured": True},
    )
    ready_now = (await client.get("/api/v1/providers/readiness", headers=headers)).json()["data"]
    assert ready_now["overall_ready"] is True
    assert "groq_free" in ready_now["capabilities"]["llm"]["active_providers"]
    assert "edge_tts_free" in ready_now["capabilities"]["tts"]["active_providers"]

    # Clean up runtime key override so later tests aren't affected.
    set_runtime_provider_key("groq_free", "")

    # Manual Google Flow clip upload onto a scene.
    ch = (
        await client.post(
            "/api/v1/channels",
            headers=headers,
            json={"name": "Flow Hybrid", "current_genre": "Space"},
        )
    ).json()["data"]
    job = (
        await client.post(
            "/api/v1/content/from-concept",
            headers=headers,
            json={"channel_id": ch["id"], "concept_prompt": "Black hole jets explained"},
        )
    ).json()["data"]
    await client.post(f"/api/v1/content/{job['id']}/research", headers=headers, json={})
    await client.post(f"/api/v1/content/{job['id']}/script", headers=headers, json={})
    await client.post(
        f"/api/v1/content/{job['id']}/produce",
        headers=headers,
        json={"repurpose_shorts": False},
    )

    scenes = (await client.get(f"/api/v1/content/{job['id']}/scenes", headers=headers)).json()["data"]
    target_scene_id = scenes[0]["id"]
    upload = await client.post(
        f"/api/v1/scenes/{target_scene_id}/upload",
        headers=headers,
        files={"file": ("google_flow_hero.mp4", b"FTYPMP4_FLOW_CLIP", "video/mp4")},
    )
    assert upload.status_code == 201
    assert upload.json()["data"]["provider"] == "manual_upload_google_flow"


async def test_encrypted_key_persistence_and_live_provider_test_endpoint(client, monkeypatch):
    headers = await _auth_headers(client, "key-persist@example.com")

    # Configure Groq key -> persisted encrypted in DB and masked in GET /providers
    cfg = await client.patch(
        "/api/v1/providers/groq_free/configure",
        headers=headers,
        json={"api_key": "gsk_test_encrypted_12345", "configured": True},
    )
    assert cfg.status_code == 200
    assert cfg.json()["data"]["is_configured"] is True

    # Simulate server restart by clearing in-memory runtime keys.
    set_runtime_provider_key("groq_free", "")

    providers_list = (await client.get("/api/v1/providers", headers=headers)).json()["data"]
    groq_row = next(p for p in providers_list if p["provider_id"] == "groq_free")
    assert groq_row["is_configured"] is True
    assert "encrypted_api_key" not in groq_row["capabilities"]
    assert groq_row["capabilities"].get("has_api_key") is True

    # Unconfigured provider returns UNCONFIGURED cleanly
    unconf = await client.post("/api/v1/providers/openai_fallback/test", headers=headers)
    assert unconf.status_code == 200
    assert unconf.json()["data"]["status"] == "UNCONFIGURED"
    assert unconf.json()["data"]["ok"] is False

    # Register and test stub provider cleanly without external network
    await client.post(
        "/api/v1/providers",
        headers=headers,
        json={
            "provider_id": "stub_llm",
            "provider_type": "llm",
            "model_or_version": "stub-v1",
            "is_enabled": True,
        },
    )
    stub_res = await client.post("/api/v1/providers/stub_llm/test", headers=headers)
    assert stub_res.status_code == 200
    assert stub_res.json()["data"]["ok"] is True
    assert stub_res.json()["data"]["status"] == "WORKING"

    # Mock test_provider_live on test-all endpoint to avoid outbound network in unit tests
    from app.modules.providers import gateway as gw_mod

    async def fake_live(db, pid, **_kwargs):
        return {
            "provider_id": pid,
            "provider_type": "llm",
            "ok": True,
            "status": "WORKING",
            "latency_ms": 12.0,
            "detail": "Mocked OK",
            "sample_preview": "OK",
        }

    monkeypatch.setattr(gw_mod, "test_provider_live", fake_live)
    all_res = await client.post("/api/v1/providers/test-all", headers=headers)
    assert all_res.status_code == 200
    assert all_res.json()["data"]["working_count"] >= 1

    set_runtime_provider_key("groq_free", "")


async def test_comfyui_video_local_capability_and_wan21_workflow_polling(client, monkeypatch):
    headers = await _auth_headers(client, "comfy-wan@example.com")

    # comfyui_video must expose capabilities.local == True so UI renders Local URL input
    providers_list = (await client.get("/api/v1/providers", headers=headers)).json()["data"]
    comfy_row = next(p for p in providers_list if p["provider_id"] == "comfyui_video")
    assert comfy_row["capabilities"].get("local") is True

    cfg_resp = await client.patch(
        "/api/v1/providers/comfyui_video/configure",
        headers=headers,
        json={
            "base_url": "http://127.0.0.1:8188",
            "model_or_version": "wan2.1_t2v_1.3B_bf16.safetensors",
            "configured": True,
        },
    )
    assert cfg_resp.status_code == 200
    assert cfg_resp.json()["data"]["is_configured"] is True

    # Verify default Wan 2.1 workflow graph & placeholder substitution
    provider = ComfyUIVideoProvider(
        base_url="http://127.0.0.1:8188",
        unet_name="wan2.1_t2v_1.3B_bf16.safetensors",
        timeout_sec=30.0,
        poll_interval_sec=0.01,
    )
    wf_16_9 = provider.build_workflow(
        VideoGenerationRequest(prompt="Futuristic robot city", duration_sec=5.0, aspect_ratio="16:9"),
        seed=42,
    )
    prompt_graph = wf_16_9["prompt"]
    assert prompt_graph["1"]["class_type"] == "UNETLoader"
    assert prompt_graph["2"]["inputs"]["type"] == "wan"
    assert prompt_graph["6"]["inputs"] == {"width": 832, "height": 480, "length": 81, "batch_size": 1}
    assert prompt_graph["11"]["class_type"] == "SaveVideo"

    # Custom template substitution
    custom_provider = ComfyUIVideoProvider(
        workflow_template={
            "1": {
                "class_type": "CustomWan",
                "inputs": {"text": "{{PROMPT}}", "w": "{{WIDTH}}", "len": "{{LENGTH}}"},
            }
        },
        poll_interval_sec=0.01,
    )
    wf_custom = custom_provider.build_workflow(
        VideoGenerationRequest(prompt="Ocean waves", duration_sec=4.0, aspect_ratio="9:16"),
        seed=7,
    )
    assert wf_custom["prompt"]["1"]["inputs"]["text"] == "Ocean waves"
    assert wf_custom["prompt"]["1"]["inputs"]["w"] == 480
    assert wf_custom["prompt"]["1"]["inputs"]["len"] == 65

    # Mock ComfyUI /prompt -> /history/{prompt_id} polling -> /view MP4 download
    history_calls = 0
    fake_mp4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 4096

    class FakeResp:
        def __init__(self, status_code: int, json_data=None, content: bytes = b""):
            self.status_code = status_code
            self._json = json_data
            self.content = content
            self.text = ""

        def json(self):
            return self._json

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, json=None):
            assert url.endswith("/prompt")
            assert "1" in json["prompt"]
            return FakeResp(200, {"prompt_id": "wan-job-123"})

        async def get(self, url, params=None):
            nonlocal history_calls
            if url.endswith("/history/wan-job-123"):
                history_calls += 1
                if history_calls == 1:
                    return FakeResp(200, {})
                return FakeResp(
                    200,
                    {
                        "wan-job-123": {
                            "status": {"completed": True, "status_str": "success"},
                            "outputs": {
                                "11": {
                                    "videos": [
                                        {
                                            "filename": "ComfyUI_Wan_00001.mp4",
                                            "subfolder": "ai_studio",
                                            "type": "output",
                                        }
                                    ]
                                }
                            },
                        }
                    },
                )
            if url.endswith("/view"):
                assert params["filename"] == "ComfyUI_Wan_00001.mp4"
                return FakeResp(200, content=fake_mp4)
            raise AssertionError(f"Unexpected GET {url}")

    monkeypatch.setattr("app.integrations.video.providers.httpx.AsyncClient", FakeAsyncClient)

    result = await provider.generate(
        VideoGenerationRequest(prompt="Cyberpunk drone shot", duration_sec=4.0, aspect_ratio="16:9")
    )
    assert history_calls == 2
    assert result["status"] == "COMPLETED"
    assert result["operation_id"] == "wan-job-123"
    assert result["filename"] == "ComfyUI_Wan_00001.mp4"
    assert result["video_bytes"] == fake_mp4
