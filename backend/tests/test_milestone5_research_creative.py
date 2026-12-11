"""Milestone 5 Research & Creative Engine verification tests."""


async def _auth_headers(client, email: str = "creative@example.com") -> dict[str, str]:
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Creative Lead",
            "workspace_name": "Creative Studio",
        },
    )
    assert resp.status_code == 201
    data = resp.json()["data"]
    return {
        "Authorization": f"Bearer {data['access_token']}",
        "X-Workspace-ID": data["workspaces"][0]["id"],
    }


async def test_opportunity_scoring_eligibility_gate_and_review(client):
    headers = await _auth_headers(client, "opp@example.com")
    ch = (
        await client.post(
            "/api/v1/channels",
            headers=headers,
            json={
                "name": "Future Tech",
                "current_genre": "AI & Robotics",
                "initial_brand_dna": {
                    "niche": "AI & Robotics",
                    "restricted_topics": ["crypto scam", "gambling"],
                },
            },
        )
    ).json()["data"]

    discovered = (
        await client.post(
            "/api/v1/opportunities/discover",
            headers=headers,
            json={
                "channel_id": ch["id"],
                "candidates": [
                    {
                        "topic": "Humanoid Robots Entering Factories in 2026",
                        "category": "emerging_trend",
                        "recommended_format": "longform_5m",
                        "components": {
                            "niche_relevance": 1.0,
                            "audience_relevance": 0.9,
                            "timeliness": 0.9,
                            "originality_potential": 0.8,
                            "research_feasibility": 0.85,
                            "competition_gap": 0.7,
                            "strategic_alignment": 0.9,
                        },
                    },
                    {
                        "topic": "How Crypto Scam Tokens Exploit Hype",
                        "category": "short_lived_viral",
                        "recommended_format": "standalone_short",
                        "components": {"niche_relevance": 1.0, "timeliness": 1.0},
                    },
                ],
            },
        )
    ).json()["data"]

    assert len(discovered) == 2
    valid_opp = discovered[0]
    blocked_opp = discovered[1]
    assert valid_opp["opportunity_score"] > 80.0
    assert blocked_opp["eligibility_blocked"] is True
    assert blocked_opp["opportunity_score"] == 0.0

    # Blocked opportunity cannot be approved.
    bad_approve = await client.post(
        f"/api/v1/opportunities/{blocked_opp['id']}/approve",
        headers=headers,
    )
    assert bad_approve.status_code == 400


async def test_custom_concept_research_dossier_script_and_originality_guard(client):
    headers = await _auth_headers(client, "script@example.com")
    ch = (
        await client.post(
            "/api/v1/channels",
            headers=headers,
            json={"name": "Science Unpacked", "current_genre": "Physics & Space"},
        )
    ).json()["data"]

    # Ingest an external article so Originality Guard can test similarity blocking.
    src = (
        await client.post(
            "/api/v1/intelligence/sources",
            headers=headers,
            json={
                "channel_id": ch["id"],
                "name": "Space Wire",
                "source_type": "trends",
                "source_url": "https://example.com/space.xml",
                "access_method": "user_provided",
            },
        )
    ).json()["data"]
    copied_paragraph = (
        "Reusable methane rocket boosters slashed orbital launch costs by sixty percent "
        "during commercial missions across multiple continents."
    )
    await client.post(
        f"/api/v1/intelligence/sources/{src['id']}/fetch",
        headers=headers,
        json={
            "auto_extract": True,
            "items": [
                {
                    "external_id": "space-1",
                    "url": "https://example.com/methane-rockets",
                    "title": "Methane Boosters",
                    "text": copied_paragraph,
                }
            ],
        },
    )

    # Create job from User Custom Concept Brief ("Director's Prompt").
    job_resp = await client.post(
        "/api/v1/content/from-concept",
        headers=headers,
        json={
            "channel_id": ch["id"],
            "stream_type": "longform_5m",
            "concept_prompt": "Explain why methane rocket engines replaced kerosene for reusable rockets.",
        },
    )
    assert job_resp.status_code == 201
    job = job_resp.json()["data"]
    assert job["input_mode"] == "user_concept"
    assert job["format"] == "16:9"

    # Build Research Dossier: a VERIFIED claim without sources must downgrade to UNVERIFIED.
    dossier = (
        await client.post(
            f"/api/v1/content/{job['id']}/research",
            headers=headers,
            json={
                "claims_override": [
                    {
                        "claim_text": "Methane burns cleaner than RP-1 kerosene reducing engine coking.",
                        "claim_type": "fact",
                        "verification_status": "VERIFIED",
                        "confidence": 0.92,
                        "sources": [
                            {"url": "https://example.com/nasa-methalox", "title": "Methalox Propulsion"}
                        ],
                    },
                    {
                        "claim_text": "Unsupported claim with no sources.",
                        "claim_type": "fact",
                        "verification_status": "VERIFIED",
                        "confidence": 0.8,
                        "sources": [],
                    },
                ]
            },
        )
    ).json()["data"]
    assert dossier["requires_human_review"] is True
    statuses = [c["verification_status"] for c in dossier["claims"]]
    assert "VERIFIED" in statuses
    assert "UNVERIFIED" in statuses

    # Storytelling playbook includes all 10 PRD patterns.
    patterns = (await client.get("/api/v1/content/storytelling-techniques", headers=headers)).json()["data"]
    assert len(patterns) == 10

    # Generate original script linked to research dossier claims.
    script_v1 = (
        await client.post(
            f"/api/v1/content/{job['id']}/script",
            headers=headers,
            json={"storytelling_pattern": "documentary"},
        )
    ).json()["data"]
    assert script_v1["version_number"] == 1
    assert script_v1["originality_passed"] is True
    assert len(script_v1["claim_refs"]) == 2
    assert len(script_v1["alternative_hooks"]) == 2

    # Copied script triggers Originality Guard flag.
    script_v2 = (
        await client.post(
            f"/api/v1/content/{job['id']}/script",
            headers=headers,
            json={"script_override_text": copied_paragraph},
        )
    ).json()["data"]
    assert script_v2["version_number"] == 2
    assert script_v2["originality_passed"] is False
    assert script_v2["status"] == "ORIGINALITY_FLAGGED"

    # Archived channel blocks new jobs.
    await client.patch(f"/api/v1/channels/{ch['id']}", headers=headers, json={"status": "ARCHIVED"})
    blocked_job = await client.post(
        "/api/v1/content/from-concept",
        headers=headers,
        json={"channel_id": ch["id"], "concept_prompt": "Should fail on archived channel"},
    )
    assert blocked_job.status_code == 400
    assert blocked_job.json()["error"]["code"] == "CHANNEL_ARCHIVED"


async def test_strategy_versioning_and_rollback(client):
    headers = await _auth_headers(client, "strat@example.com")
    ch = (
        await client.post(
            "/api/v1/channels",
            headers=headers,
            json={"name": "Finance Lab", "current_genre": "Macro & Markets"},
        )
    ).json()["data"]

    v1_list = (await client.get(f"/api/v1/channels/{ch['id']}/strategy", headers=headers)).json()["data"]
    assert len(v1_list) == 1
    assert v1_list[0]["version_number"] == 1

    # Create strategy v2.
    v2 = (
        await client.post(
            f"/api/v1/channels/{ch['id']}/strategy/versions",
            headers=headers,
            json={
                "strategy": {
                    "hook_approaches": ["bold-stat"],
                    "duration_preferences": {"longform_5m_sec": 320},
                },
                "change_reason": "Test bold-stat hooks",
            },
        )
    ).json()["data"]
    assert v2["version_number"] == 2
    assert v2["approval_status"] == "ACTIVE"

    # Rollback to v1 -> creates v3 with v1's strategy active.
    rolled = (await client.post(f"/api/v1/channels/{ch['id']}/strategy/rollback/1", headers=headers)).json()[
        "data"
    ]
    assert rolled["version_number"] == 3
    assert rolled["approval_status"] == "ACTIVE"
    assert rolled["strategy"] == v1_list[0]["strategy"]
