"""Milestone 8 Cross-Platform Analytics & Diagnosis verification tests."""


async def _auth_headers(client, email: str = "ana@example.com") -> dict[str, str]:
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Analytics Lead",
            "workspace_name": "Analytics Studio",
        },
    )
    assert resp.status_code == 201
    data = resp.json()["data"]
    return {
        "Authorization": f"Bearer {data['access_token']}",
        "X-Workspace-ID": data["workspaces"][0]["id"],
    }


async def _create_published_job(
    client,
    headers: dict[str, str],
    *,
    channel_id: str,
    yt_acc_id: str,
    ig_acc_id: str | None = None,
    stream_type: str = "longform_5m",
    concept: str = "Test topic",
) -> tuple[str, str, str | None]:
    job = (
        await client.post(
            "/api/v1/content/from-concept",
            headers=headers,
            json={"channel_id": channel_id, "stream_type": stream_type, "concept_prompt": concept},
        )
    ).json()["data"]
    jid = job["id"]
    await client.post(f"/api/v1/content/{jid}/research", headers=headers, json={})
    await client.post(f"/api/v1/content/{jid}/script", headers=headers, json={})
    await client.post(
        f"/api/v1/content/{jid}/produce",
        headers=headers,
        json={"repurpose_shorts": False},
    )
    yt_pub = (
        await client.post(
            f"/api/v1/content/{jid}/publish",
            headers=headers,
            json={"connected_account_id": yt_acc_id, "use_stub_transport": True},
        )
    ).json()["data"]

    ig_pub_id = None
    if ig_acc_id and stream_type != "longform_5m":
        ig_pub = (
            await client.post(
                f"/api/v1/content/{jid}/publish",
                headers=headers,
                json={
                    "connected_account_id": ig_acc_id,
                    "use_stub_transport": True,
                    "public_media_base_url": "https://cdn.example.com",
                },
            )
        ).json()["data"]
        ig_pub_id = ig_pub["id"]
    return jid, yt_pub["id"], ig_pub_id


async def test_missing_metrics_stay_unavailable_and_low_impressions_rule(client):
    headers = await _auth_headers(client, "missing@example.com")
    ch = (
        await client.post(
            "/api/v1/channels",
            headers=headers,
            json={
                "name": "Analytics Channel",
                "current_genre": "Tech",
                "approval_policies": {
                    "longform_5m": "autopilot",
                    "derived_short": "autopilot",
                    "standalone_short": "autopilot",
                },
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
                "external_account_id": "UC_ANA_1",
                "access_token": "tok-yt",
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
                "external_account_id": "IG_ANA_1",
                "access_token": "tok-ig",
            },
        )
    ).json()["data"]

    jid, yt_pub_id, ig_pub_id = await _create_published_job(
        client,
        headers,
        channel_id=ch["id"],
        yt_acc_id=yt_acc["id"],
        ig_acc_id=ig_acc["id"],
        stream_type="standalone_short",
        concept="AI glasses teardown",
    )

    # Sync YT with missing watch_time_minutes -> must be UNAVAILABLE & None (never 0).
    await client.post(
        f"/api/v1/analytics/publishing/{yt_pub_id}/sync",
        headers=headers,
        json={
            "measurement_period": "24h",
            "metrics_override": {"views": 18, "impressions": 40, "impressions_ctr": 1.2, "likes": 3},
        },
    )
    yt_metrics = (
        await client.get(f"/api/v1/analytics/content/{jid}?platform=youtube", headers=headers)
    ).json()["data"]["metrics"]
    assert yt_metrics["views"]["value"] == 18.0
    assert yt_metrics["watch_time_minutes"]["value"] is None
    assert yt_metrics["watch_time_minutes"]["data_status"] == "UNAVAILABLE"

    # Sync IG metrics on same Short -> separate IG definitions preserved.
    await client.post(
        f"/api/v1/analytics/publishing/{ig_pub_id}/sync",
        headers=headers,
        json={
            "measurement_period": "24h",
            "metrics_override": {"plays": 240, "reach": 190, "saves": 14},
        },
    )
    overview = (await client.get("/api/v1/analytics/overview", headers=headers)).json()["data"]
    assert overview["youtube"]["totals"]["views"] == 18.0
    assert overview["instagram"]["totals"]["plays"] == 240.0
    assert overview["instagram"]["totals"]["reach"] == 190.0

    # PRD 5.6: Low impressions alone must NOT diagnose thumbnail failure.
    diag = (
        await client.post(
            f"/api/v1/analytics/content/{jid}/diagnose",
            headers=headers,
            json={"platform": "youtube", "measurement_period": "24h"},
        )
    ).json()["data"]
    assert diag["comparability_level"] == "LOW COMPARABILITY"
    assert diag["problem"] == "low_initial_distribution"
    assert len(diag["alternative_explanations"]) >= 1


async def test_high_comparability_peer_group_diagnoses_low_packaging_ctr(client):
    headers = await _auth_headers(client, "peers@example.com")
    ch = (
        await client.post(
            "/api/v1/channels",
            headers=headers,
            json={
                "name": "Peer Channel",
                "current_genre": "Science",
                "approval_policies": {
                    "longform_5m": "autopilot",
                    "derived_short": "autopilot",
                    "standalone_short": "autopilot",
                },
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
                "external_account_id": "UC_PEERS",
                "access_token": "tok-peers",
            },
        )
    ).json()["data"]

    # Create 3 healthy peer videos so comparison group hits HIGH COMPARABILITY.
    for idx in range(3):
        _, pid, _ = await _create_published_job(
            client,
            headers,
            channel_id=ch["id"],
            yt_acc_id=yt_acc["id"],
            stream_type="longform_5m",
            concept=f"Science peer deep dive {idx}",
        )
        await client.post(
            f"/api/v1/analytics/publishing/{pid}/sync",
            headers=headers,
            json={
                "measurement_period": "24h",
                "metrics_override": {
                    "views": 1200,
                    "impressions": 15000,
                    "impressions_ctr": 6.4,
                    "average_percentage_viewed": 48.0,
                },
            },
        )

    # Create 4th video with strong impressions (5000) but weak CTR (1.5% vs 6.4% median).
    target_jid, target_pid, _ = await _create_published_job(
        client,
        headers,
        channel_id=ch["id"],
        yt_acc_id=yt_acc["id"],
        stream_type="longform_5m",
        concept="Underperforming packaging test video",
    )
    await client.post(
        f"/api/v1/analytics/publishing/{target_pid}/sync",
        headers=headers,
        json={
            "measurement_period": "24h",
            "metrics_override": {
                "views": 110,
                "impressions": 5000,
                "impressions_ctr": 1.5,
                "average_percentage_viewed": 46.0,
            },
        },
    )

    diag = (
        await client.post(
            f"/api/v1/analytics/content/{target_jid}/diagnose",
            headers=headers,
            json={"platform": "youtube", "measurement_period": "24h"},
        )
    ).json()["data"]
    assert diag["comparability_level"] == "HIGH COMPARABILITY"
    assert diag["confidence"] == "moderate"
    assert diag["problem"] == "low_packaging_ctr"
    assert diag["experiment_required"] is True
