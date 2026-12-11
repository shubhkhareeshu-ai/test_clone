"""Milestone 9 Learning, Memory & Controlled Strategy Evolution verification tests."""


async def _auth_headers(client, email: str = "learn@example.com") -> dict[str, str]:
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Learning Architect",
            "workspace_name": "Evolution Studio",
        },
    )
    assert resp.status_code == 201
    data = resp.json()["data"]
    return {
        "Authorization": f"Bearer {data['access_token']}",
        "X-Workspace-ID": data["workspaces"][0]["id"],
    }


async def test_memory_channel_isolation_and_lifecycle_flagging(client):
    headers = await _auth_headers(client, "mem@example.com")
    ch_a = (
        await client.post(
            "/api/v1/channels",
            headers=headers,
            json={"name": "Channel Alpha", "current_genre": "AI"},
        )
    ).json()["data"]
    ch_b = (
        await client.post(
            "/api/v1/channels",
            headers=headers,
            json={"name": "Channel Beta", "current_genre": "Cooking"},
        )
    ).json()["data"]

    m_a = (
        await client.post(
            "/api/v1/memory",
            headers=headers,
            json={
                "channel_id": ch_a["id"],
                "memory_type": "episodic",
                "category": "retention",
                "content": "Contrarian AI hardware hooks lifted retention to 54%.",
                "evidences": [["analytics_snapshot", "job-123"]],
            },
        )
    ).json()["data"]

    await client.post(
        "/api/v1/memory",
        headers=headers,
        json={
            "channel_id": ch_b["id"],
            "memory_type": "channel",
            "category": "recipe",
            "content": "Secret pasta recipe channel memory must never leak to Channel Alpha.",
        },
    )

    # Retrieve for Channel Alpha -> Channel Beta memory must NOT leak.
    res_a = (
        await client.post(
            "/api/v1/memory/retrieve",
            headers=headers,
            json={"channel_id": ch_a["id"], "query": "hooks retention recipe"},
        )
    ).json()["data"]
    assert len(res_a) == 1
    assert res_a[0]["id"] == m_a["id"]

    # Mark Channel Alpha memory OUTDATED -> excluded by default, visibly flagged when requested.
    await client.post(
        f"/api/v1/memory/{m_a['id']}/lifecycle",
        headers=headers,
        json={"status": "OUTDATED"},
    )
    active_only = (
        await client.post(
            "/api/v1/memory/retrieve",
            headers=headers,
            json={"channel_id": ch_a["id"], "query": "hooks retention"},
        )
    ).json()["data"]
    assert len(active_only) == 0

    with_flagged = (
        await client.post(
            "/api/v1/memory/retrieve",
            headers=headers,
            json={"channel_id": ch_a["id"], "query": "hooks retention", "include_flagged": True},
        )
    ).json()["data"]
    assert len(with_flagged) == 1
    assert with_flagged[0]["flagged"] is True
    assert with_flagged[0]["status"] == "OUTDATED"


async def test_learning_experiment_lifecycle_3_tier_governance_and_rollback(client):
    headers = await _auth_headers(client, "evo@example.com")
    ch = (
        await client.post(
            "/api/v1/channels",
            headers=headers,
            json={"name": "Evo Channel", "current_genre": "Deep Tech"},
        )
    ).json()["data"]

    # Create 3 content jobs to act as experiment sample videos.
    job_ids = []
    for i in range(3):
        j = (
            await client.post(
                "/api/v1/content/from-concept",
                headers=headers,
                json={"channel_id": ch["id"], "concept_prompt": f"Experiment sample video {i}"},
            )
        ).json()["data"]
        job_ids.append(j["id"])

    # 1. Single-video learning starts PROVISIONAL and cannot alter strategy.
    l_low = (
        await client.post(
            "/api/v1/learning",
            headers=headers,
            json={
                "channel_id": ch["id"],
                "learning_type": "combined",
                "category": "hook",
                "observation": "1 video with question-stat hook scored 5.8% CTR vs 4.0% baseline.",
                "hypothesis": "question-stat hooks improve 24h CTR by >= 15%.",
                "sample_size": 1,
                "proposed_change": {"parameter_group": "hook_preference", "value": "question-stat"},
                "conflicting_external_claim": "Generic blog claims bold shock titles always win.",
            },
        )
    ).json()["data"]
    assert l_low["status"] == "PROVISIONAL"
    assert l_low["evidence_strength"] == "insufficient"
    assert (
        l_low["conflict_report"]["resolution_rule"] == "channel_validated_evidence_over_external_popularity"
    )

    unvalidated_apply = await client.post(
        f"/api/v1/learning/{l_low['id']}/apply-strategy",
        headers=headers,
        json={"auto_apply_low_risk": True},
    )
    assert unvalidated_apply.status_code == 409

    # 2. Run controlled experiment; <3 samples -> INCONCLUSIVE.
    exp = (
        await client.post(
            "/api/v1/experiments",
            headers=headers,
            json={
                "learning_record_id": l_low["id"],
                "variable_tested": "hook_preference",
                "primary_metric": "impressions_ctr",
                "baseline_value": 4.0,
                "min_improvement_pct": 15.0,
                "min_evidence_samples": 3,
            },
        )
    ).json()["data"]

    await client.post(
        f"/api/v1/experiments/{exp['id']}/results",
        headers=headers,
        json={"content_job_id": job_ids[0], "measured_values": {"impressions_ctr": 5.2}},
    )
    early_eval = (await client.post(f"/api/v1/experiments/{exp['id']}/evaluate", headers=headers)).json()[
        "data"
    ]
    assert early_eval["outcome"] == "INCONCLUSIVE"

    # Add 2 more winning samples (total 3, avg ~5.2 >= 4.6 target) -> SUCCESS -> VALIDATED!
    for jid, val in [(job_ids[1], 5.1), (job_ids[2], 5.3)]:
        await client.post(
            f"/api/v1/experiments/{exp['id']}/results",
            headers=headers,
            json={"content_job_id": jid, "measured_values": {"impressions_ctr": val}},
        )
    final_eval = (await client.post(f"/api/v1/experiments/{exp['id']}/evaluate", headers=headers)).json()[
        "data"
    ]
    assert final_eval["outcome"] == "SUCCESS"

    # Low-risk validated learning auto-applies -> Strategy v2 created!
    applied = await client.post(
        f"/api/v1/learning/{l_low['id']}/apply-strategy",
        headers=headers,
        json={"auto_apply_low_risk": True},
    )
    assert applied.status_code == 200
    assert applied.json()["data"]["strategy_version_number"] == 2
    assert applied.json()["data"]["strategy"]["hook_approaches"][0] == "question-stat"

    # Rollback restores v1 as v3.
    rolled = await client.post(f"/api/v1/channels/{ch['id']}/strategy/rollback/1", headers=headers)
    assert rolled.status_code == 200
    assert rolled.json()["data"]["version_number"] == 3
    assert rolled.json()["data"]["strategy"]["hook_approaches"][0] != "question-stat"

    # 3. Level 2 (Medium Risk) requires explicit human approval even after validation.
    l_med = (
        await client.post(
            "/api/v1/learning",
            headers=headers,
            json={
                "channel_id": ch["id"],
                "learning_type": "internal",
                "category": "storytelling",
                "observation": "Reverse-chronology improved completion rate.",
                "hypothesis": "Switching primary storytelling to reverse-chronology lifts retention.",
                "sample_size": 5,
                "proposed_change": {
                    "parameter_group": "storytelling_approach",
                    "value": "reverse-chronology",
                },
            },
        )
    ).json()["data"]
    exp2 = (
        await client.post(
            "/api/v1/experiments",
            headers=headers,
            json={
                "learning_record_id": l_med["id"],
                "variable_tested": "storytelling_approach",
                "primary_metric": "average_percentage_viewed",
                "baseline_value": 35.0,
                "min_improvement_pct": 10.0,
                "min_evidence_samples": 2,
            },
        )
    ).json()["data"]
    for jid, val in [(job_ids[0], 44.0), (job_ids[1], 46.0)]:
        await client.post(
            f"/api/v1/experiments/{exp2['id']}/results",
            headers=headers,
            json={"content_job_id": jid, "measured_values": {"average_percentage_viewed": val}},
        )
    await client.post(f"/api/v1/experiments/{exp2['id']}/evaluate", headers=headers)

    needs_approval = await client.post(
        f"/api/v1/learning/{l_med['id']}/apply-strategy",
        headers=headers,
        json={"auto_apply_low_risk": True},
    )
    assert needs_approval.status_code == 409
    assert needs_approval.json()["error"]["code"] == "HUMAN_APPROVAL_REQUIRED"

    await client.post(
        f"/api/v1/learning/{l_med['id']}/review",
        headers=headers,
        json={"approved": True},
    )
    med_applied = await client.post(
        f"/api/v1/learning/{l_med['id']}/apply-strategy",
        headers=headers,
        json={"auto_apply_low_risk": True},
    )
    assert med_applied.status_code == 200
    assert med_applied.json()["data"]["strategy"]["storytelling_preferences"] == ["reverse-chronology"]

    # 4. Level 3 (High Risk) is ALWAYS blocked.
    l_high = (
        await client.post(
            "/api/v1/learning",
            headers=headers,
            json={
                "channel_id": ch["id"],
                "learning_type": "internal",
                "category": "security",
                "observation": "Attempted permission change.",
                "hypothesis": "Should never be permitted.",
                "sample_size": 10,
                "proposed_change": {"parameter_group": "permissions", "value": "admin_all"},
            },
        )
    ).json()["data"]
    high_review = await client.post(
        f"/api/v1/learning/{l_high['id']}/review",
        headers=headers,
        json={"approved": True},
    )
    assert high_review.status_code == 403
    assert high_review.json()["error"]["code"] == "HIGH_RISK_AUTONOMOUS_BLOCKED"
