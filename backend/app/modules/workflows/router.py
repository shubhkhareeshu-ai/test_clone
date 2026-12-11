"""Workflow definitions, runs, control actions, events, and live SSE telemetry routes."""

import asyncio
import json
from uuid import UUID

from fastapi import APIRouter, Depends, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import WorkspaceContext, require_role
from app.core.database import get_db
from app.core.permissions import WorkspaceRole
from app.core.responses import success_response
from app.modules.workflows.models import WorkflowDefinition, WorkflowRun, WorkflowStep
from app.modules.workflows.schemas import (
    ResolveApprovalRequest,
    WorkflowDefinitionCreateRequest,
    WorkflowDefinitionOut,
    WorkflowEventOut,
    WorkflowRunOut,
    WorkflowRunStartRequest,
    WorkflowStepOut,
)
from app.orchestration.engine import (
    cancel_workflow_run,
    create_workflow_definition,
    get_workflow_run,
    list_workflow_definitions,
    list_workflow_events,
    list_workflow_runs,
    pause_workflow_run,
    resolve_approval_step,
    resume_workflow_run,
    start_workflow_run,
)
from app.orchestration.event_bus import event_bus

router = APIRouter(prefix="/workflows", tags=["Workflows"])

DEFAULT_PRODUCTION_DAG = {
    "steps": [
        {"key": "research", "agent": "research_agent", "queue_class": "intelligence", "depends_on": []},
        {"key": "script", "agent": "script_agent", "queue_class": "general", "depends_on": ["research"]},
        {
            "key": "scene_plan",
            "agent": "scene_planning_agent",
            "queue_class": "general",
            "depends_on": ["script"],
        },
        {
            "key": "voiceover",
            "agent": "voiceover_agent",
            "queue_class": "media",
            "depends_on": ["scene_plan"],
        },
        {
            "key": "visuals_stock",
            "agent": "stock_clips_agent",
            "queue_class": "media",
            "depends_on": ["scene_plan"],
        },
        {
            "key": "visuals_image",
            "agent": "image_agent",
            "queue_class": "media",
            "depends_on": ["scene_plan"],
        },
        {
            "key": "visuals_ai_video",
            "agent": "ai_video_agent",
            "queue_class": "media",
            "depends_on": ["scene_plan"],
        },
        {
            "key": "media_supervise",
            "agent": "media_production_supervisor",
            "queue_class": "media",
            "depends_on": ["voiceover", "visuals_stock", "visuals_image", "visuals_ai_video"],
        },
        {
            "key": "viral_edl",
            "agent": "viral_editing_guide_agent",
            "queue_class": "general",
            "depends_on": ["media_supervise"],
        },
        {"key": "render", "agent": "editing_agent", "queue_class": "media", "depends_on": ["viral_edl"]},
        {"key": "packaging", "agent": "packaging_agent", "queue_class": "general", "depends_on": ["render"]},
        {"key": "quality", "agent": "qa_agent", "queue_class": "general", "depends_on": ["packaging"]},
        {
            "key": "repurpose_shorts",
            "agent": "shorts_repurposer_agent",
            "queue_class": "media",
            "depends_on": ["quality"],
            "condition": "stream_type == 'longform_5m'",
        },
        {
            "key": "approval",
            "type": "human_approval",
            "depends_on": ["quality"],
            "condition": "approval_policy == 'approval_required'",
        },
        {
            "key": "publish",
            "agent": "publishing_agent",
            "queue_class": "general",
            "depends_on": ["approval"],
        },
    ]
}


def _step_to_out(step: WorkflowStep) -> WorkflowStepOut:
    return WorkflowStepOut(
        id=step.id,
        step_key=step.step_key,
        step_type=step.step_type,
        agent_id=step.agent_id,
        queue_class=step.queue_class,
        depends_on=list(step.depends_on or []),
        condition=step.condition,
        status=step.status,
        attempt_number=step.attempt_number,
        max_attempts=step.max_attempts,
        worker_id=step.worker_id,
        output_reference=step.output_reference,
        error=step.error,
        started_at=step.started_at,
        completed_at=step.completed_at,
    )


def _run_to_out(run: WorkflowRun) -> WorkflowRunOut:
    return WorkflowRunOut(
        id=run.id,
        workspace_id=run.workspace_id,
        channel_id=run.channel_id,
        workflow_definition_id=run.workflow_definition_id,
        content_job_id=run.content_job_id,
        status=run.status,
        current_step=run.current_step,
        context=run.context,
        correlation_id=run.correlation_id,
        started_at=run.started_at,
        completed_at=run.completed_at,
        created_at=run.created_at,
        steps=[_step_to_out(s) for s in run.steps],
    )


def _def_to_out(wf_def: WorkflowDefinition) -> WorkflowDefinitionOut:
    return WorkflowDefinitionOut(
        id=wf_def.id,
        name=wf_def.name,
        version=wf_def.version,
        definition=wf_def.definition,
        status=wf_def.status,
        created_at=wf_def.created_at,
    )


@router.get("/definitions")
async def get_definitions(
    _: WorkspaceContext = Depends(require_role(WorkspaceRole.VIEWER)),
    db: AsyncSession = Depends(get_db),
):
    defs = await list_workflow_definitions(db)
    return success_response([_def_to_out(d).model_dump(mode="json") for d in defs])


@router.post("/definitions", status_code=status.HTTP_201_CREATED)
async def post_definition(
    payload: WorkflowDefinitionCreateRequest,
    _: WorkspaceContext = Depends(require_role(WorkspaceRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    wf_def = await create_workflow_definition(db, name=payload.name, definition=payload.definition)
    return success_response(_def_to_out(wf_def).model_dump(mode="json"))


@router.post("/definitions/seed-defaults", status_code=status.HTTP_201_CREATED)
async def seed_default_definitions(
    _: WorkspaceContext = Depends(require_role(WorkspaceRole.EDITOR)),
    db: AsyncSession = Depends(get_db),
):
    existing = await db.scalar(
        select(WorkflowDefinition)
        .where(WorkflowDefinition.name == "video_production_pipeline")
        .order_by(WorkflowDefinition.version.desc())
        .limit(1)
    )
    if existing:
        return success_response(_def_to_out(existing).model_dump(mode="json"))
    wf_def = await create_workflow_definition(
        db,
        name="video_production_pipeline",
        definition=DEFAULT_PRODUCTION_DAG,
    )
    return success_response(_def_to_out(wf_def).model_dump(mode="json"))


@router.get("")
async def get_runs(
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.VIEWER)),
    db: AsyncSession = Depends(get_db),
):
    runs = await list_workflow_runs(db, ctx.workspace_id)
    return success_response([_run_to_out(r).model_dump(mode="json") for r in runs])


@router.post("/runs", status_code=status.HTTP_201_CREATED)
async def post_start_run(
    payload: WorkflowRunStartRequest,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.EDITOR)),
    db: AsyncSession = Depends(get_db),
):
    run = await start_workflow_run(
        db,
        workspace_id=ctx.workspace_id,
        workflow_definition_id=payload.workflow_definition_id,
        channel_id=payload.channel_id,
        content_job_id=payload.content_job_id,
        context=payload.context,
    )
    return success_response(_run_to_out(run).model_dump(mode="json"))


@router.get("/{workflow_id}")
async def get_run_detail(
    workflow_id: UUID,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.VIEWER)),
    db: AsyncSession = Depends(get_db),
):
    run = await get_workflow_run(db, ctx.workspace_id, workflow_id)
    return success_response(_run_to_out(run).model_dump(mode="json"))


@router.post("/{workflow_id}/pause")
async def post_pause(
    workflow_id: UUID,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.EDITOR)),
    db: AsyncSession = Depends(get_db),
):
    run = await pause_workflow_run(db, ctx.workspace_id, workflow_id)
    return success_response(_run_to_out(run).model_dump(mode="json"))


@router.post("/{workflow_id}/resume")
async def post_resume(
    workflow_id: UUID,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.EDITOR)),
    db: AsyncSession = Depends(get_db),
):
    run = await resume_workflow_run(db, ctx.workspace_id, workflow_id)
    return success_response(_run_to_out(run).model_dump(mode="json"))


@router.post("/{workflow_id}/cancel")
async def post_cancel(
    workflow_id: UUID,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.EDITOR)),
    db: AsyncSession = Depends(get_db),
):
    run = await cancel_workflow_run(db, ctx.workspace_id, workflow_id)
    return success_response(_run_to_out(run).model_dump(mode="json"))


@router.post("/{workflow_id}/steps/{step_key}/resolve-approval")
async def post_resolve_approval(
    workflow_id: UUID,
    step_key: str,
    payload: ResolveApprovalRequest,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.REVIEWER)),
    db: AsyncSession = Depends(get_db),
):
    run = await resolve_approval_step(
        db,
        workspace_id=ctx.workspace_id,
        run_id=workflow_id,
        step_key=step_key,
        approved=payload.approved,
        reviewer_id=ctx.user.id,
        notes=payload.notes,
    )
    return success_response(_run_to_out(run).model_dump(mode="json"))


@router.get("/{workflow_id}/events")
async def get_run_events(
    workflow_id: UUID,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.VIEWER)),
    db: AsyncSession = Depends(get_db),
):
    events = await list_workflow_events(db, ctx.workspace_id, workflow_id)
    out = [
        WorkflowEventOut(
            id=ev.id,
            workflow_run_id=ev.workflow_run_id,
            workflow_step_id=ev.workflow_step_id,
            event_type=ev.event_type,
            payload=ev.payload,
            created_at=ev.created_at,
        ).model_dump(mode="json")
        for ev in events
    ]
    return success_response(out)


@router.get("/{workflow_id}/stream")
async def stream_run_events(
    workflow_id: UUID,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.VIEWER)),
    db: AsyncSession = Depends(get_db),
):
    await get_workflow_run(db, ctx.workspace_id, workflow_id)
    queue = event_bus.subscribe(str(workflow_id))

    async def event_generator():
        try:
            hello = json.dumps({"event_type": "stream.connected", "workflow_run_id": str(workflow_id)})
            yield f"data: {hello}\n\n"
            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=15.0)
                    yield f"data: {json.dumps(event)}\n\n"
                except TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            event_bus.unsubscribe(str(workflow_id), queue)

    return StreamingResponse(event_generator(), media_type="text/event-stream")
