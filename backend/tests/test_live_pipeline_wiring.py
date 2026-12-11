"""Verification tests for live agent gateway wiring, packaging LLM SEO, and signed media previews."""

from types import SimpleNamespace

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import AgentExecutionContext
from app.agents.production.packaging_agent import PackagingAgent
from app.agents.production.voiceover_agent import VoiceoverAgent
from app.integrations.storage.providers import LocalFileStorageProvider
from app.modules.channels.schemas import ChannelCreateRequest
from app.modules.channels.service import create_channel
from app.modules.content.script_service import generate_script_version
from app.modules.content.service import create_content_job_from_concept
from app.modules.opportunities.service import discover_opportunities
from app.modules.providers import gateway as gw_mod
from app.modules.research.service import build_research_dossier
from app.modules.users.models import User, Workspace, WorkspaceMember


async def test_live_research_script_voiceover_packaging_wiring(
    db_session: AsyncSession, monkeypatch
) -> None:
    user = User(email="live-pipe@example.com", full_name="Live", password_hash="h", status="ACTIVE")
    db_session.add(user)
    await db_session.flush()
    ws = Workspace(owner_user_id=user.id, name="Live Studio", status="ACTIVE")
    db_session.add(ws)
    await db_session.flush()
    db_session.add(WorkspaceMember(workspace_id=ws.id, user_id=user.id, role="OWNER"))
    await db_session.commit()

    ch = await create_channel(
        db_session,
        workspace_id=ws.id,
        user_id=user.id,
        payload=ChannelCreateRequest(name="Live AI", current_genre="AI Tech"),
    )
    job = await create_content_job_from_concept(
        db_session,
        workspace_id=ws.id,
        channel_id=ch.id,
        concept_prompt="How Edge AI works",
        stream_type="short_60s",
    )

    async def fake_live(db, *, provider_type, operation, call_fn, **_kwargs):
        if provider_type == "search":
            return gw_mod.GatewayResult(
                provider_id="google_news_rss",
                result=[
                    {
                        "title": "Edge AI Milestone",
                        "url": "https://example.org/edge-ai",
                        "published_at": "2026",
                    }
                ],
            )
        if provider_type == "llm" and operation == "research_synthesis":
            payload = (
                '{"research_summary": "Live synthesized summary.", '
                '"timeline": [{"phase": "2026", "summary": "Live fact"}], '
                '"extra_claims": [{"claim_text": "Verified Edge AI speedup", '
                '"source_index": 0, "confidence": 0.88}]}'
            )
            return gw_mod.GatewayResult(provider_id="gemini_primary", result=SimpleNamespace(text=payload))
        if provider_type == "llm" and operation == "script_generation":
            payload = (
                '{"hook": "Live Hook!", "alternative_hooks": ["Alt Hook"], '
                '"sections": [{"section": "intro", "narration": "Live LLM script body.", '
                '"pattern_interrupt": true}]}'
            )
            return gw_mod.GatewayResult(provider_id="gemini_primary", result=SimpleNamespace(text=payload))
        if provider_type == "llm" and operation == "packaging_seo":
            payload = (
                '{"seo_title": "Live Edge AI Title", "thumbnail_prompt": "Glowing neural chip", '
                '"post_caption": "Live Caption", "hashtags": ["#EdgeAI", "#Tech"], "tags": ["edgeai"]}'
            )
            return gw_mod.GatewayResult(provider_id="gemini_primary", result=SimpleNamespace(text=payload))
        if provider_type == "tts":
            return gw_mod.GatewayResult(
                provider_id="edge_tts_free",
                result={
                    "provider_id": "edge_tts_free",
                    "audio_bytes": b"ID3_LIVE_MP3_BYTES" * 20,
                    "mime_type": "audio/mpeg",
                    "duration_sec": 6.0,
                    "word_timestamps": [],
                },
            )
        if provider_type == "image":
            return gw_mod.GatewayResult(
                provider_id="pollinations_free",
                result={
                    "provider_id": "pollinations_free",
                    "image_bytes": b"\x89PNG\r\n\x1a\n" + b"0" * 150,
                    "mime_type": "image/png",
                },
            )
        return None

    monkeypatch.setattr("app.modules.research.service.execute_live_or_none", fake_live)
    monkeypatch.setattr("app.modules.content.script_service.execute_live_or_none", fake_live)
    monkeypatch.setattr("app.agents.production.voiceover_agent.execute_live_or_none", fake_live)
    monkeypatch.setattr("app.agents.production.packaging_agent.execute_live_or_none", fake_live)

    dossier = await build_research_dossier(
        db_session, workspace_id=ws.id, content_job_id=job.id, force_live=True
    )
    assert dossier.research_summary == "Live synthesized summary."
    assert any(c.verification_status == "VERIFIED" for c in dossier.claims)

    script = await generate_script_version(
        db_session, workspace_id=ws.id, content_job_id=job.id, force_live=True
    )
    assert script.hook == "Live Hook!"
    assert "Live LLM script body." in script.script_content["full_narration"]

    ctx = AgentExecutionContext(
        workspace_id=ws.id,
        channel_id=ch.id,
        content_job_id=job.id,
        storage=LocalFileStorageProvider(),
    )
    vo_out = await VoiceoverAgent().execute(db_session, {"force_live": True}, ctx)
    assert len(vo_out["word_timestamps"]) > 0

    pkg_out = await PackagingAgent().execute(db_session, {"force_live": True}, ctx)
    assert pkg_out["seo_title"] == "Live Edge AI Title"
    assert "#EdgeAI" in pkg_out["hashtags"]

    # Live trending opportunity discovery (Google News RSS + Google Trends + LLM)
    async def fake_opp_live(db, *, provider_type, operation, call_fn, **_kwargs):
        if provider_type == "search":
            return gw_mod.GatewayResult(
                provider_id="google_news_rss",
                result=[{"title": "New AI Chip Breakthrough", "url": "https://example.org/chip"}],
            )
        if provider_type == "llm" and operation == "opportunity_synthesis":
            payload = (
                '{"opportunities": [{"topic": "Why New AI Chips Change Edge Devices", '
                '"category": "breaking_trend", "recommended_format": "longform_5m", '
                '"source_url": "https://example.org/chip", "timeliness": 0.95}]}'
            )
            return gw_mod.GatewayResult(provider_id="ollama_local", result=SimpleNamespace(text=payload))
        return None

    async def fake_trends(*_args, **_kwargs):
        return [{"title": "Edge NPU", "url": "https://trends.google.com/trending/rss?geo=IN"}]

    monkeypatch.setattr("app.modules.opportunities.service.execute_live_or_none", fake_opp_live)
    monkeypatch.setattr("app.modules.opportunities.service.fetch_google_trends_rss", fake_trends)

    opps = await discover_opportunities(
        db_session, workspace_id=ws.id, channel_id=ch.id, force_live=True
    )
    assert len(opps) == 1
    assert opps[0].topic == "Why New AI Chips Change Edge Devices"
    assert opps[0].opportunity_score > 70.0


async def test_renders_preview_url_and_signed_asset_endpoint(client: AsyncClient) -> None:
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "preview-test@example.com",
            "password": "StrongPassword!123",
            "full_name": "Preview Op",
            "workspace_name": "Preview Studio",
        },
    )
    assert reg.status_code == 201
    token = reg.json()["data"]["access_token"]
    ws_id = reg.json()["data"]["workspaces"][0]["id"]
    headers = {"Authorization": f"Bearer {token}", "X-Workspace-ID": ws_id}

    ch = (
        await client.post(
            "/api/v1/channels", headers=headers, json={"name": "Preview Ch", "current_genre": "Tech"}
        )
    ).json()["data"]
    job = (
        await client.post(
            "/api/v1/content/from-concept",
            headers=headers,
            json={"channel_id": ch["id"], "concept_prompt": "How SSDs work"},
        )
    ).json()["data"]
    await client.post(f"/api/v1/content/{job['id']}/research", headers=headers, json={})
    await client.post(f"/api/v1/content/{job['id']}/script", headers=headers, json={})
    await client.post(
        f"/api/v1/content/{job['id']}/produce",
        headers=headers,
        json={"repurpose_shorts": False},
    )

    renders = (await client.get(f"/api/v1/content/{job['id']}/renders", headers=headers)).json()["data"]
    assets = renders["assets"]
    assert assets and assets[0]["preview_url"].startswith("/api/v1/assets/")

    ok_preview = await client.get(assets[0]["preview_url"])
    assert ok_preview.status_code == 200
    assert len(ok_preview.content) > 0

    bad_sig = await client.get(assets[0]["preview_url"] + "tamper")
    assert bad_sig.status_code == 403
