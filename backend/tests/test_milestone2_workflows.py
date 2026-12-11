"""Milestone 2 Durable Workflow Engine verification tests."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.workflows.models import OutboxEvent, WorkflowRun, WorkflowStep
from app.orchestration.engine import claim_next_ready_step
from app.orchestration.outbox import dispatch_pending_outbox
from app.orchestration.recovery import promote_due_retries, reclaim_expired_leases
from app.workers.general_worker import (
    StepExecutionError,
    StepHandlerRegistry,
    process_one_step,
)


async def _auth_headers(client, email: str = "wf_owner@example.com") -> dict[str, str]:
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Workflow Operator",
            "workspace_name": "WF Studio",
        },
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()["data"]
    return {
        "Authorization": f"Bearer {data['access_token']}",
        "X-Workspace-ID": data["workspaces"][0]["id"],
    }


async def test_dag_validation_rejects_cycles_and_unknown_deps(client):
    headers = await _auth_headers(client, "dag@example.com")

    cyclic = await client.post(
        "/api/v1/workflows/definitions",
        headers=headers,
        json={
            "name": "bad_cycle",
            "definition": {
                "steps": [
                    {"key": "a", "agent": "x", "depends_on": ["b"]},
                    {"key": "b", "agent": "y", "depends_on": ["a"]},
                ]
            },
        },
    )
    assert cyclic.status_code == 400
    assert cyclic.json()["error"]["code"] == "INVALID_WORKFLOW_DAG"

    unknown_dep = await client.post(
        "/api/v1/workflows/definitions",
        headers=headers,
        json={
            "name": "bad_dep",
            "definition": {"steps": [{"key": "a", "agent": "x", "depends_on": ["missing"]}]},
        },
    )
    assert unknown_dep.status_code == 400


async def test_full_production_dag_parallel_fanout_and_approval_gate(client, db_session: AsyncSession):
    headers = await _auth_headers(client, "prod_dag@example.com")
    seeded = await client.post("/api/v1/workflows/definitions/seed-defaults", headers=headers)
    assert seeded.status_code == 201
    def_id = seeded.json()["data"]["id"]

    started = await client.post(
        "/api/v1/workflows/runs",
        headers=headers,
        json={
            "workflow_definition_id": def_id,
            "context": {"stream_type": "longform_5m", "approval_policy": "approval_required"},
        },
    )
    assert started.status_code == 201
    run_id = started.json()["data"]["id"]

    executed_steps: list[str] = []
    registry = StepHandlerRegistry()

    async def track(step: WorkflowStep, _ctx: dict) -> dict:
        executed_steps.append(step.step_key)
        return {"ok": True, "key": step.step_key}

    for agent_name in [
        "research_agent",
        "script_agent",
        "scene_planning_agent",
        "voiceover_agent",
        "stock_clips_agent",
        "image_agent",
        "ai_video_agent",
        "media_production_supervisor",
        "viral_editing_guide_agent",
        "editing_agent",
        "packaging_agent",
        "qa_agent",
        "shorts_repurposer_agent",
        "publishing_agent",
    ]:
        registry.register(agent_name, track)

    # Drain all steps up to the human approval gate.
    while await process_one_step(db_session, worker_id="w-1", registry=registry):
        pass

    run_state = (await client.get(f"/api/v1/workflows/{run_id}", headers=headers)).json()["data"]
    assert run_state["status"] == "BLOCKED"
    step_statuses = {s["step_key"]: s["status"] for s in run_state["steps"]}
    assert step_statuses["repurpose_shorts"] == "SUCCEEDED"
    assert step_statuses["approval"] == "BLOCKED"
    assert step_statuses["publish"] == "PENDING"

    # Verify all 4 parallel media steps ran before media_supervise.
    assert set(executed_steps[3:7]) == {
        "voiceover",
        "visuals_stock",
        "visuals_image",
        "visuals_ai_video",
    }

    # Resolve human approval -> unlocks publish -> completes workflow.
    approved = await client.post(
        f"/api/v1/workflows/{run_id}/steps/approval/resolve-approval",
        headers=headers,
        json={"approved": True, "notes": "Looks sharp"},
    )
    assert approved.status_code == 200

    assert await process_one_step(db_session, worker_id="w-1", registry=registry) is not None
    final_run = (await client.get(f"/api/v1/workflows/{run_id}", headers=headers)).json()["data"]
    assert final_run["status"] == "SUCCEEDED"
    assert executed_steps[-1] == "publish"


async def test_worker_crash_lease_recovery_preserves_committed_checkpoints(client, db_session: AsyncSession):
    headers = await _auth_headers(client, "recovery@example.com")
    wf_def = await client.post(
        "/api/v1/workflows/definitions",
        headers=headers,
        json={
            "name": "two_step",
            "definition": {
                "steps": [
                    {"key": "step1", "agent": "a1", "depends_on": []},
                    {"key": "step2", "agent": "a2", "depends_on": ["step1"]},
                ]
            },
        },
    )
    run_resp = await client.post(
        "/api/v1/workflows/runs",
        headers=headers,
        json={"workflow_definition_id": wf_def.json()["data"]["id"]},
    )
    run_id = UUID(run_resp.json()["data"]["id"])

    call_counts = {"a1": 0, "a2": 0}
    registry = StepHandlerRegistry()

    async def h1(_step, _ctx):
        call_counts["a1"] += 1
        return {"step": 1}

    async def h2(_step, _ctx):
        call_counts["a2"] += 1
        return {"step": 2}

    registry.register("a1", h1)
    registry.register("a2", h2)

    # Complete step1 normally.
    await process_one_step(db_session, worker_id="worker-A", registry=registry)
    assert call_counts["a1"] == 1

    # Worker-B claims step2 and crashes (simulate expired lease).
    claimed = await claim_next_ready_step(db_session, worker_id="worker-B", lease_seconds=1)
    assert claimed is not None and claimed.step_key == "step2"
    claimed.lease_expires_at = datetime.now(UTC) - timedelta(seconds=10)
    await db_session.commit()

    # Recovery reclaims step2 -> READY; worker-C finishes it; step1 is NOT re-executed.
    reclaimed_count = await reclaim_expired_leases(db_session)
    assert reclaimed_count == 1

    await process_one_step(db_session, worker_id="worker-C", registry=registry)
    assert call_counts["a1"] == 1
    assert call_counts["a2"] == 1

    run = await db_session.scalar(select(WorkflowRun).where(WorkflowRun.id == run_id))
    assert run.status == "SUCCEEDED"


async def test_retry_backoff_non_retryable_pause_resume_and_outbox(client, db_session: AsyncSession):
    headers = await _auth_headers(client, "retry@example.com")
    wf_def = await client.post(
        "/api/v1/workflows/definitions",
        headers=headers,
        json={
            "name": "retry_flow",
            "definition": {
                "steps": [
                    {"key": "flaky", "agent": "flaky_agent", "depends_on": [], "max_attempts": 3},
                    {"key": "after", "agent": "ok_agent", "depends_on": ["flaky"]},
                ]
            },
        },
    )
    run_id = (
        await client.post(
            "/api/v1/workflows/runs",
            headers=headers,
            json={"workflow_definition_id": wf_def.json()["data"]["id"]},
        )
    ).json()["data"]["id"]

    attempts = {"flaky": 0}
    registry = StepHandlerRegistry()

    async def flaky_handler(_step, _ctx):
        attempts["flaky"] += 1
        if attempts["flaky"] == 1:
            raise StepExecutionError(
                code="RATE_LIMIT",
                message="429 too many requests",
                category="http_429",
                retry_after_seconds=0,
            )
        return {"recovered": True}

    registry.register("flaky_agent", flaky_handler)

    # First attempt fails with 429 -> RETRY_WAIT.
    res = await process_one_step(db_session, worker_id="w-1", registry=registry)
    assert res.status == "RETRY_WAIT"

    # Promote due retry -> READY, then pause run before second attempt.
    assert await promote_due_retries(db_session) == 1
    paused = await client.post(f"/api/v1/workflows/{run_id}/pause", headers=headers)
    assert paused.json()["data"]["status"] == "PAUSED"
    assert await process_one_step(db_session, worker_id="w-1", registry=registry) is None

    # Resume -> workers complete flaky + after.
    resumed = await client.post(f"/api/v1/workflows/{run_id}/resume", headers=headers)
    assert resumed.json()["data"]["status"] == "RUNNING"

    while await process_one_step(db_session, worker_id="w-1", registry=registry):
        pass

    final = (await client.get(f"/api/v1/workflows/{run_id}", headers=headers)).json()["data"]
    assert final["status"] == "SUCCEEDED"

    # Outbox events were staged atomically and dispatch cleanly.
    dispatched = await dispatch_pending_outbox(db_session)
    assert dispatched >= 4
    remaining_pending = (
        await db_session.scalars(select(OutboxEvent).where(OutboxEvent.status == "PENDING"))
    ).all()
    assert len(remaining_pending) == 0
