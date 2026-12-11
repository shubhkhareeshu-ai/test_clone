"""Milestone 7 Multi-Platform Publishing (YouTube & Instagram) verification tests."""

from uuid import UUID

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.integrations.storage.providers import LocalFileStorageProvider
from app.integrations.youtube.adapter import StubYouTubeTransport, YouTubePlatformAdapter
from app.modules.channels.models import ConnectedAccount
from app.modules.publishing.service import publish_content_job, reconcile_publishing_record


async def _auth_headers(client, email: str = "pub@example.com") -> tuple[dict[str, str], UUID]:
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Publisher Lead",
            "workspace_name": "Pub Studio",
        },
    )
    assert resp.status_code == 201
    data = resp.json()["data"]
    ws_id = UUID(data["workspaces"][0]["id"])
    return (
        {
            "Authorization": f"Bearer {data['access_token']}",
            "X-Workspace-ID": str(ws_id),
        },
        ws_id,
    )


async def test_youtube_instagram_publishing_idempotency_and_format_guards(client):
    headers, _ = await _auth_headers(client, "ytig@example.com")
    ch = (
        await client.post(
            "/api/v1/channels",
            headers=headers,
            json={
                "name": "Global Tech",
                "current_genre": "Tech & AI",
                "approval_policies": {
                    "longform_5m": "approval_required",
                    "derived_short": "autopilot",
                    "standalone_short": "autopilot",
                },
                "schedule_config": {"auto_repurpose_derived_shorts": True, "derived_shorts_count": 2},
            },
        )
    ).json()["data"]

    yt_acc = (
        await client.post(
            "/api/v1/accounts/connect",
            headers=headers,
            json={
                "channel_id": ch["id"],
                "platform": "youtube",
                "external_account_id": "UC_GLOBAL_TECH",
                "display_name": "Global Tech YT",
                "access_token": "yt-secret-token",
            },
        )
    ).json()["data"]
    ig_acc = (
        await client.post(
            "/api/v1/accounts/connect",
            headers=headers,
            json={
                "channel_id": ch["id"],
                "platform": "instagram",
                "external_account_id": "1784140000001",
                "display_name": "@globaltech.ig",
                "access_token": "ig-secret-token",
            },
        )
    ).json()["data"]

    # OAuth URL builder smoke check.
    oauth_url = await client.get("/api/v1/accounts/oauth/instagram/start", headers=headers)
    assert oauth_url.status_code == 200
    assert "facebook.com" in oauth_url.json()["data"]["authorization_url"]

    # Create 5-min job -> research -> script -> produce (+ 2 derived 9:16 shorts).
    job = (
        await client.post(
            "/api/v1/content/from-concept",
            headers=headers,
            json={"channel_id": ch["id"], "stream_type": "longform_5m", "concept_prompt": "Next-gen NPUs"},
        )
    ).json()["data"]
    job_id = job["id"]
    await client.post(f"/api/v1/content/{job_id}/research", headers=headers, json={})
    await client.post(f"/api/v1/content/{job_id}/script", headers=headers, json={})
    await client.post(f"/api/v1/content/{job_id}/produce", headers=headers, json={})

    # Unapproved master job cannot publish!
    unapproved_pub = await client.post(
        f"/api/v1/content/{job_id}/publish",
        headers=headers,
        json={"connected_account_id": yt_acc["id"], "use_stub_transport": True},
    )
    assert unapproved_pub.status_code == 409
    assert unapproved_pub.json()["error"]["code"] == "APPROVAL_REQUIRED"

    # Approve master job.
    pending = (await client.get("/api/v1/approvals?decision=PENDING", headers=headers)).json()["data"]
    app_id = next(a["id"] for a in pending if a["content_job_id"] == job_id)
    await client.post(f"/api/v1/approvals/{app_id}/approve", headers=headers, json={})

    # 16:9 longform cannot publish to Instagram Reels.
    bad_ig = await client.post(
        f"/api/v1/content/{job_id}/publish",
        headers=headers,
        json={
            "connected_account_id": ig_acc["id"],
            "use_stub_transport": True,
            "public_media_base_url": "https://cdn.example.com",
        },
    )
    assert bad_ig.status_code == 400
    assert bad_ig.json()["error"]["code"] == "INSTAGRAM_FORMAT_INVALID"

    # Publish 5-min master to YouTube.
    pub_yt_1 = await client.post(
        f"/api/v1/content/{job_id}/publish",
        headers=headers,
        json={"connected_account_id": yt_acc["id"], "use_stub_transport": True},
    )
    assert pub_yt_1.status_code == 201
    p1 = pub_yt_1.json()["data"]
    assert p1["status"] == "PUBLISHED"
    assert "youtube.com/watch" in p1["permalink"]

    # Idempotency check: re-publishing exact version returns same record without extra quota charge.
    pub_yt_2 = await client.post(
        f"/api/v1/content/{job_id}/publish",
        headers=headers,
        json={"connected_account_id": yt_acc["id"], "use_stub_transport": True},
    )
    assert pub_yt_2.json()["data"]["id"] == p1["id"]

    # Publish derived 9:16 Short to BOTH YouTube Shorts and Instagram Reels.
    all_jobs = (await client.get("/api/v1/content", headers=headers)).json()["data"]
    derived_short = next(j for j in all_jobs if j["parent_job_id"] == job_id)

    short_yt = await client.post(
        f"/api/v1/content/{derived_short['id']}/publish",
        headers=headers,
        json={"connected_account_id": yt_acc["id"], "use_stub_transport": True},
    )
    assert short_yt.status_code == 201
    assert "youtube.com/shorts" in short_yt.json()["data"]["permalink"]

    short_ig = await client.post(
        f"/api/v1/content/{derived_short['id']}/publish",
        headers=headers,
        json={
            "connected_account_id": ig_acc["id"],
            "use_stub_transport": True,
            "public_media_base_url": "https://cdn.example.com",
        },
    )
    assert short_ig.status_code == 201
    assert "instagram.com/reel" in short_ig.json()["data"]["permalink"]


async def test_uncertain_publish_reconciliation_and_quota_guard(client, db_session: AsyncSession):
    headers, ws_id = await _auth_headers(client, "reconcile@example.com")
    ch = (
        await client.post(
            "/api/v1/channels",
            headers=headers,
            json={
                "name": "Quota & Recovery",
                "current_genre": "Finance",
                "approval_policies": {
                    "longform_5m": "autopilot",
                    "derived_short": "autopilot",
                    "standalone_short": "autopilot",
                },
                "schedule_config": {"auto_repurpose_derived_shorts": False},
            },
        )
    ).json()["data"]
    yt_acc = (
        await client.post(
            "/api/v1/accounts/connect",
            headers=headers,
            json={
                "channel_id": ch["id"],
                "platform": "youtube",
                "external_account_id": "UC_RECONCILE",
                "access_token": "yt-token-2",
            },
        )
    ).json()["data"]

    job = (
        await client.post(
            "/api/v1/content/from-concept",
            headers=headers,
            json={"channel_id": ch["id"], "stream_type": "longform_5m", "concept_prompt": "Bond yields 2026"},
        )
    ).json()["data"]
    job_id = UUID(job["id"])
    acc_id = UUID(yt_acc["id"])

    await client.post(f"/api/v1/content/{job_id}/research", headers=headers, json={})
    await client.post(f"/api/v1/content/{job_id}/script", headers=headers, json={})
    await client.post(
        f"/api/v1/content/{job_id}/produce",
        headers=headers,
        json={"repurpose_shorts": False},
    )

    transport = StubYouTubeTransport(simulate_uncertain_once=True)
    yt_adapter = YouTubePlatformAdapter(transport=transport)

    # Timeout after YouTube accepted upload -> UNCERTAIN state persisted.
    uncertain_rec = await publish_content_job(
        db_session,
        workspace_id=ws_id,
        content_job_id=job_id,
        connected_account_id=acc_id,
        youtube_adapter=yt_adapter,
    )
    assert uncertain_rec.status == "UNCERTAIN"
    assert uncertain_rec.external_upload_session_id is not None

    # Blind retry is blocked until reconciliation runs!
    with pytest.raises(AppError) as exc_info:
        await publish_content_job(
            db_session,
            workspace_id=ws_id,
            content_job_id=job_id,
            connected_account_id=acc_id,
            youtube_adapter=yt_adapter,
        )
    assert exc_info.value.code == "RECONCILIATION_REQUIRED"

    # Reconcile resolves to PUBLISHED using stored session URI.
    reconciled = await reconcile_publishing_record(
        db_session,
        workspace_id=ws_id,
        publishing_id=uncertain_rec.id,
        youtube_adapter=yt_adapter,
    )
    assert reconciled.status == "PUBLISHED"
    assert reconciled.platform_content_id is not None

    # Quota guard blocks upload if daily_quota_used >= 9000.
    db_acc = await db_session.scalar(select(ConnectedAccount).where(ConnectedAccount.id == acc_id))
    db_acc.daily_quota_used = 9500
    await db_session.commit()

    job2 = (
        await client.post(
            "/api/v1/content/from-concept",
            headers=headers,
            json={
                "channel_id": ch["id"],
                "stream_type": "standalone_short",
                "concept_prompt": "Inflation tip",
            },
        )
    ).json()["data"]
    await client.post(f"/api/v1/content/{job2['id']}/research", headers=headers, json={})
    await client.post(f"/api/v1/content/{job2['id']}/script", headers=headers, json={})
    await client.post(f"/api/v1/content/{job2['id']}/produce", headers=headers, json={})

    quota_err = await client.post(
        f"/api/v1/content/{job2['id']}/publish",
        headers=headers,
        json={"connected_account_id": yt_acc["id"], "use_stub_transport": True},
    )
    assert quota_err.status_code == 429
    assert quota_err.json()["error"]["code"] == "YOUTUBE_QUOTA_EXHAUSTED"


async def test_signed_storage_delivery_endpoint(client):
    store = LocalFileStorageProvider()
    key = await store.put_object("test_signed/sample.mp4", b"SIGNED_VIDEO_OK")
    signed_url = await store.get_presigned_url(key, expires_in_sec=300)
    path_and_query = signed_url.replace("http://localhost:8000", "")

    ok = await client.get(path_and_query)
    assert ok.status_code == 200
    assert ok.content == b"SIGNED_VIDEO_OK"

    tampered = path_and_query[:-4] + "0000"
    bad = await client.get(tampered)
    assert bad.status_code == 403
