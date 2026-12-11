"""Milestone 6 Media Production (Supervisor + 8 Sub-Agents) & QA Gatekeeper tests."""


async def _auth_headers(client, email: str = "prod@example.com") -> dict[str, str]:
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Media Director",
            "workspace_name": "Production Studio",
        },
    )
    assert resp.status_code == 201
    data = resp.json()["data"]
    return {
        "Authorization": f"Bearer {data['access_token']}",
        "X-Workspace-ID": data["workspaces"][0]["id"],
    }


async def test_full_8_subagent_production_repurposer_and_scene_regen(client):
    headers = await _auth_headers(client, "director@example.com")
    ch = (
        await client.post(
            "/api/v1/channels",
            headers=headers,
            json={
                "name": "AI Frontiers",
                "current_genre": "AI Agents",
                "approval_policies": {
                    "longform_5m": "approval_required",
                    "derived_short": "autopilot",
                    "standalone_short": "autopilot",
                },
                "schedule_config": {
                    "auto_repurpose_derived_shorts": True,
                    "derived_shorts_count": 3,
                },
            },
        )
    ).json()["data"]

    job = (
        await client.post(
            "/api/v1/content/from-concept",
            headers=headers,
            json={
                "channel_id": ch["id"],
                "stream_type": "longform_5m",
                "concept_prompt": "How autonomous AI agent teams coordinate complex video production.",
            },
        )
    ).json()["data"]
    job_id = job["id"]

    await client.post(f"/api/v1/content/{job_id}/research", headers=headers, json={})
    await client.post(f"/api/v1/content/{job_id}/script", headers=headers, json={})

    prod_resp = await client.post(
        f"/api/v1/content/{job_id}/produce",
        headers=headers,
        json={"repurpose_shorts": True, "run_qa": True},
    )
    assert prod_resp.status_code == 201, prod_resp.text
    prod = prod_resp.json()["data"]

    assert prod["scene_plan"]["total_scenes"] >= 4
    assert prod["qa"]["overall_status"] in {"PASS", "WARNING"}
    assert prod["derived_shorts"]["count"] == 3

    # Verify master EDL, render, packaging, and derived 9:16 shorts.
    edl = (await client.get(f"/api/v1/content/{job_id}/edl", headers=headers)).json()["data"]
    assert edl["edl_blueprint"]["output_profile"] == "1920x1080"
    assert edl["edl_blueprint"]["retention_rules"]["loudness_target_lufs"] == -14.0

    renders = (await client.get(f"/api/v1/content/{job_id}/renders", headers=headers)).json()["data"]
    assert renders["renders"][0]["status"] == "SUCCEEDED"

    pkg = (await client.get(f"/api/v1/content/{job_id}/package", headers=headers)).json()["data"]
    assert pkg["thumbnail_asset_id"] is not None
    assert len(pkg["hashtags"]) >= 2
    assert len(pkg["chapters"]) >= 1

    # Check derived 9:16 child jobs were auto-approved under derived_short=autopilot.
    all_jobs = (await client.get("/api/v1/content", headers=headers)).json()["data"]
    derived = [j for j in all_jobs if j["parent_job_id"] == job_id]
    assert len(derived) == 3
    assert all(d["format"] == "9:16" and d["status"] == "APPROVED" for d in derived)

    # Master job awaits manual approval -> approve it.
    approvals = (await client.get("/api/v1/approvals?decision=PENDING", headers=headers)).json()["data"]
    master_app = next(a for a in approvals if a["content_job_id"] == job_id)
    approved = await client.post(
        f"/api/v1/approvals/{master_app['id']}/approve",
        headers=headers,
        json={"feedback_notes": "Sharp pacing and thumbnail"},
    )
    assert approved.json()["data"]["decision"] == "APPROVED"

    # Regenerate ONLY Scene #2 -> unrelated scenes keep exact assets, and prior approval invalidates.
    scenes_before = (await client.get(f"/api/v1/content/{job_id}/scenes", headers=headers)).json()["data"]
    s1_before = scenes_before[0]["selected_asset_id"]
    s2_before = scenes_before[1]["selected_asset_id"]
    s3_before = scenes_before[2]["selected_asset_id"]

    regen = await client.post(
        f"/api/v1/scenes/{scenes_before[1]['id']}/regenerate",
        headers=headers,
        json={"new_prompt": "Updated cinematic macro shot"},
    )
    assert regen.status_code == 200
    assert regen.json()["data"]["selected_asset_id"] != s2_before

    scenes_after = (await client.get(f"/api/v1/content/{job_id}/scenes", headers=headers)).json()["data"]
    assert scenes_after[0]["selected_asset_id"] == s1_before
    assert scenes_after[2]["selected_asset_id"] == s3_before

    all_approvals = (await client.get("/api/v1/approvals", headers=headers)).json()["data"]
    invalidated = [a for a in all_approvals if a["id"] == master_app["id"]]
    assert invalidated[0]["decision"] == "INVALIDATED"


async def test_critical_qa_failure_blocks_approval_and_publishing(client):
    headers = await _auth_headers(client, "qablock@example.com")
    ch = (
        await client.post(
            "/api/v1/channels",
            headers=headers,
            json={"name": "QA Channel", "current_genre": "History"},
        )
    ).json()["data"]
    job = (
        await client.post(
            "/api/v1/content/from-concept",
            headers=headers,
            json={"channel_id": ch["id"], "concept_prompt": "Ancient maritime navigation methods."},
        )
    ).json()["data"]

    # Run QA before producing script/audio/render -> must FAIL and block.
    qa_resp = await client.post(f"/api/v1/content/{job['id']}/qa", headers=headers)
    assert qa_resp.status_code == 201
    qa = qa_resp.json()["data"]
    assert qa["overall_status"] == "FAIL"
    assert len(qa["blocking_failures"]) >= 3

    updated_job = (await client.get(f"/api/v1/content/{job['id']}", headers=headers)).json()["data"]
    assert updated_job["status"] == "QA_FAILED"
