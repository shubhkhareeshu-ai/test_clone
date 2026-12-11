"""Durable PostgreSQL-backed workflow execution engine."""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import AppError
from app.modules.workflows.models import (
    WorkflowDefinition,
    WorkflowEvent,
    WorkflowRun,
    WorkflowStep,
)
from app.orchestration.outbox import enqueue_outbox_event
from app.orchestration.state_machine import (
    TERMINAL_STATES,
    WorkflowStatus,
    classify_failure_outcome,
    validate_step_transition,
)
from app.orchestration.validator import validate_workflow_definition


def _as_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt


def _evaluate_condition(condition: str | None, context: dict[str, Any]) -> bool:
    """Safely evaluate simple `key == 'value'` or `key != 'value'` conditions."""
    if not condition:
        return True
    text = condition.strip()
    if "==" in text:
        key, raw_val = [part.strip() for part in text.split("==", 1)]
        expected = raw_val.strip("'\"")
        return str(context.get(key, "")) == expected
    if "!=" in text:
        key, raw_val = [part.strip() for part in text.split("!=", 1)]
        expected = raw_val.strip("'\"")
        return str(context.get(key, "")) != expected
    return bool(context.get(text))


def _record_event(
    db: AsyncSession,
    *,
    run_id: UUID,
    step_id: UUID | None,
    event_type: str,
    payload: dict[str, Any],
) -> None:
    db.add(
        WorkflowEvent(
            workflow_run_id=run_id,
            workflow_step_id=step_id,
            event_type=event_type,
            payload=payload,
        )
    )
    enqueue_outbox_event(
        db,
        event_type=event_type,
        aggregate_id=str(run_id),
        payload={"workflow_run_id": str(run_id), "step_id": str(step_id) if step_id else None, **payload},
    )


async def create_workflow_definition(
    db: AsyncSession,
    *,
    name: str,
    definition: dict[str, Any],
) -> WorkflowDefinition:
    steps = validate_workflow_definition(definition)
    max_ver = await db.scalar(
        select(func.coalesce(func.max(WorkflowDefinition.version), 0)).where(WorkflowDefinition.name == name)
    )
    next_ver = int(max_ver or 0) + 1
    wf_def = WorkflowDefinition(
        name=name,
        version=next_ver,
        definition={"workflow": name, "version": next_ver, "steps": steps},
        status="ACTIVE",
    )
    db.add(wf_def)
    await db.commit()
    await db.refresh(wf_def)
    return wf_def


async def list_workflow_definitions(db: AsyncSession) -> list[WorkflowDefinition]:
    return list(
        (
            await db.scalars(
                select(WorkflowDefinition).order_by(
                    WorkflowDefinition.name.asc(), WorkflowDefinition.version.desc()
                )
            )
        ).all()
    )


async def _unlock_ready_steps(db: AsyncSession, run: WorkflowRun) -> None:
    """Evaluate all PENDING steps in a run and unlock eligible ones."""
    steps = (
        await db.scalars(
            select(WorkflowStep)
            .where(WorkflowStep.workflow_run_id == run.id)
            .order_by(WorkflowStep.created_at.asc())
        )
    ).all()

    status_by_key = {s.step_key: s.status for s in steps}
    changed = True
    while changed:
        changed = False
        for step in steps:
            if step.status != WorkflowStatus.PENDING.value:
                continue
            deps = list(step.depends_on or [])
            if any(
                status_by_key.get(d) in {WorkflowStatus.FAILED.value, WorkflowStatus.CANCELLED.value}
                for d in deps
            ):
                continue
            if not all(
                status_by_key.get(d) in {WorkflowStatus.SUCCEEDED.value, WorkflowStatus.SKIPPED.value}
                for d in deps
            ):
                continue

            if not _evaluate_condition(step.condition, run.context):
                validate_step_transition(step.status, WorkflowStatus.SKIPPED.value)
                step.status = WorkflowStatus.SKIPPED.value
                step.completed_at = datetime.now(UTC)
                status_by_key[step.step_key] = step.status
                _record_event(
                    db,
                    run_id=run.id,
                    step_id=step.id,
                    event_type="step.skipped",
                    payload={"step_key": step.step_key, "condition": step.condition},
                )
                changed = True
                continue

            if step.step_type == "human_approval":
                validate_step_transition(step.status, WorkflowStatus.BLOCKED.value)
                step.status = WorkflowStatus.BLOCKED.value
                status_by_key[step.step_key] = step.status
                _record_event(
                    db,
                    run_id=run.id,
                    step_id=step.id,
                    event_type="approval.requested",
                    payload={"step_key": step.step_key},
                )
            else:
                validate_step_transition(step.status, WorkflowStatus.READY.value)
                step.status = WorkflowStatus.READY.value
                status_by_key[step.step_key] = step.status
                _record_event(
                    db,
                    run_id=run.id,
                    step_id=step.id,
                    event_type="step.ready",
                    payload={"step_key": step.step_key, "queue_class": step.queue_class},
                )
            changed = True

    _evaluate_run_completion(db, run, steps)


def _evaluate_run_completion(db: AsyncSession, run: WorkflowRun, steps: list[WorkflowStep]) -> None:
    if run.status in {WorkflowStatus.PAUSED.value, WorkflowStatus.CANCELLED.value}:
        return
    statuses = [s.status for s in steps]
    if all(st in {WorkflowStatus.SUCCEEDED.value, WorkflowStatus.SKIPPED.value} for st in statuses):
        run.status = WorkflowStatus.SUCCEEDED.value
        run.completed_at = datetime.now(UTC)
        _record_event(
            db,
            run_id=run.id,
            step_id=None,
            event_type="workflow.completed",
            payload={"status": WorkflowStatus.SUCCEEDED.value},
        )
    elif any(st == WorkflowStatus.FAILED.value for st in statuses) and not any(
        st in {WorkflowStatus.READY.value, WorkflowStatus.RUNNING.value, WorkflowStatus.RETRY_WAIT.value}
        for st in statuses
    ):
        run.status = WorkflowStatus.FAILED.value
        run.completed_at = datetime.now(UTC)
        _record_event(
            db,
            run_id=run.id,
            step_id=None,
            event_type="workflow.failed",
            payload={"status": WorkflowStatus.FAILED.value},
        )
    elif any(st == WorkflowStatus.BLOCKED.value for st in statuses) and not any(
        st in {WorkflowStatus.READY.value, WorkflowStatus.RUNNING.value} for st in statuses
    ):
        run.status = WorkflowStatus.BLOCKED.value


async def start_workflow_run(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    workflow_definition_id: UUID,
    channel_id: UUID | None = None,
    content_job_id: UUID | None = None,
    context: dict[str, Any] | None = None,
    correlation_id: str | None = None,
) -> WorkflowRun:
    wf_def = await db.scalar(
        select(WorkflowDefinition).where(WorkflowDefinition.id == workflow_definition_id)
    )
    if not wf_def:
        raise AppError("WORKFLOW_DEF_NOT_FOUND", "Workflow definition not found.", status_code=404)

    now = datetime.now(UTC)
    run = WorkflowRun(
        workspace_id=workspace_id,
        channel_id=channel_id,
        workflow_definition_id=wf_def.id,
        content_job_id=content_job_id,
        status=WorkflowStatus.READY.value,
        context=context or {},
        correlation_id=correlation_id or str(uuid4()),
        started_at=now,
    )
    db.add(run)
    await db.flush()

    for raw_step in wf_def.definition.get("steps", []):
        step = WorkflowStep(
            workflow_run_id=run.id,
            step_key=raw_step["key"],
            step_type=raw_step.get("type", "agent"),
            agent_id=raw_step.get("agent"),
            queue_class=raw_step.get("queue_class", "general"),
            depends_on=raw_step.get("depends_on", []),
            condition=raw_step.get("condition"),
            status=WorkflowStatus.PENDING.value,
            max_attempts=int(raw_step.get("max_attempts", 3)),
            idempotency_key=f"{run.id}:{raw_step['key']}",
        )
        db.add(step)
    await db.flush()

    _record_event(
        db,
        run_id=run.id,
        step_id=None,
        event_type="workflow.started",
        payload={"workflow_name": wf_def.name, "version": wf_def.version},
    )
    await _unlock_ready_steps(db, run)
    await db.commit()
    return await get_workflow_run(db, workspace_id, run.id)


async def get_workflow_run(db: AsyncSession, workspace_id: UUID, run_id: UUID) -> WorkflowRun:
    run = await db.scalar(
        select(WorkflowRun)
        .options(selectinload(WorkflowRun.steps))
        .where(WorkflowRun.id == run_id, WorkflowRun.workspace_id == workspace_id)
    )
    if not run:
        raise AppError("WORKFLOW_RUN_NOT_FOUND", "Workflow run not found.", status_code=404)
    return run


async def list_workflow_runs(db: AsyncSession, workspace_id: UUID, limit: int = 50) -> list[WorkflowRun]:
    return list(
        (
            await db.scalars(
                select(WorkflowRun)
                .options(selectinload(WorkflowRun.steps))
                .where(WorkflowRun.workspace_id == workspace_id)
                .order_by(WorkflowRun.created_at.desc())
                .limit(limit)
            )
        ).all()
    )


async def claim_next_ready_step(
    db: AsyncSession,
    *,
    worker_id: str,
    queue_class: str | None = None,
    lease_seconds: int = 120,
) -> WorkflowStep | None:
    """Atomically claim one READY step belonging to an active WorkflowRun."""
    stmt = (
        select(WorkflowStep)
        .join(WorkflowRun, WorkflowRun.id == WorkflowStep.workflow_run_id)
        .where(
            WorkflowStep.status == WorkflowStatus.READY.value,
            WorkflowRun.status.in_([WorkflowStatus.READY.value, WorkflowStatus.RUNNING.value]),
        )
        .order_by(WorkflowStep.created_at.asc())
        .limit(1)
    )
    if queue_class:
        stmt = stmt.where(WorkflowStep.queue_class == queue_class)
    if db.bind and db.bind.dialect.name != "sqlite":
        stmt = stmt.with_for_update(skip_locked=True)

    step = await db.scalar(stmt)
    if not step:
        return None

    validate_step_transition(step.status, WorkflowStatus.RUNNING.value)
    now = datetime.now(UTC)
    step.status = WorkflowStatus.RUNNING.value
    step.attempt_number += 1
    step.worker_id = worker_id
    step.heartbeat_at = now
    step.lease_expires_at = now + timedelta(seconds=lease_seconds)
    step.started_at = step.started_at or now

    run = await db.scalar(select(WorkflowRun).where(WorkflowRun.id == step.workflow_run_id))
    if run:
        run.status = WorkflowStatus.RUNNING.value
        run.current_step = step.step_key

    _record_event(
        db,
        run_id=step.workflow_run_id,
        step_id=step.id,
        event_type="step.started",
        payload={"step_key": step.step_key, "worker_id": worker_id, "attempt": step.attempt_number},
    )
    await db.commit()
    await db.refresh(step)
    return step


async def complete_step(
    db: AsyncSession,
    *,
    step_id: UUID,
    output_reference: dict[str, Any] | None = None,
    checkpoint_data: dict[str, Any] | None = None,
) -> WorkflowStep:
    step = await db.scalar(select(WorkflowStep).where(WorkflowStep.id == step_id))
    if not step:
        raise AppError("WORKFLOW_STEP_NOT_FOUND", "Workflow step not found.", status_code=404)

    validate_step_transition(step.status, WorkflowStatus.SUCCEEDED.value)
    now = datetime.now(UTC)
    step.status = WorkflowStatus.SUCCEEDED.value
    step.output_reference = output_reference or {}
    if checkpoint_data is not None:
        step.checkpoint_data = checkpoint_data
    step.completed_at = now
    step.lease_expires_at = None
    step.worker_id = None
    step.error = {}

    run = await db.scalar(select(WorkflowRun).where(WorkflowRun.id == step.workflow_run_id))
    if run and output_reference:
        merged_ctx = dict(run.context)
        merged_ctx[f"step_{step.step_key}"] = output_reference
        run.context = merged_ctx

    _record_event(
        db,
        run_id=step.workflow_run_id,
        step_id=step.id,
        event_type="step.succeeded",
        payload={"step_key": step.step_key},
    )
    if run:
        await _unlock_ready_steps(db, run)
    await db.commit()
    await db.refresh(step)
    return step


async def fail_step(
    db: AsyncSession,
    *,
    step_id: UUID,
    error_code: str,
    error_message: str,
    error_category: str = "unknown",
    retry_after_seconds: int | None = None,
    checkpoint_data: dict[str, Any] | None = None,
) -> WorkflowStep:
    step = await db.scalar(select(WorkflowStep).where(WorkflowStep.id == step_id))
    if not step:
        raise AppError("WORKFLOW_STEP_NOT_FOUND", "Workflow step not found.", status_code=404)

    target_status, next_retry_at = classify_failure_outcome(
        error_category=error_category,
        attempt_number=step.attempt_number,
        max_attempts=step.max_attempts,
        retry_after_seconds=retry_after_seconds,
    )
    validate_step_transition(step.status, target_status)
    step.status = target_status
    step.next_retry_at = next_retry_at
    step.lease_expires_at = None
    step.worker_id = None
    if checkpoint_data is not None:
        step.checkpoint_data = checkpoint_data
    step.error = {
        "code": error_code,
        "message": error_message,
        "category": error_category,
        "attempt": step.attempt_number,
    }

    _record_event(
        db,
        run_id=step.workflow_run_id,
        step_id=step.id,
        event_type=f"step.{target_status.lower()}",
        payload={"step_key": step.step_key, "error": step.error},
    )

    run = await db.scalar(
        select(WorkflowRun)
        .options(selectinload(WorkflowRun.steps))
        .where(WorkflowRun.id == step.workflow_run_id)
    )
    if run:
        _evaluate_run_completion(db, run, run.steps)
    await db.commit()
    await db.refresh(step)
    return step


async def resolve_approval_step(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    run_id: UUID,
    step_key: str,
    approved: bool,
    reviewer_id: UUID,
    notes: str = "",
) -> WorkflowRun:
    run = await get_workflow_run(db, workspace_id, run_id)
    step = next((s for s in run.steps if s.step_key == step_key), None)
    if not step:
        raise AppError("WORKFLOW_STEP_NOT_FOUND", f"Step '{step_key}' not found.", status_code=404)
    if step.status != WorkflowStatus.BLOCKED.value:
        raise AppError("STEP_NOT_BLOCKED", f"Step '{step_key}' is not awaiting approval.", status_code=409)

    now = datetime.now(UTC)
    if approved:
        validate_step_transition(step.status, WorkflowStatus.SUCCEEDED.value)
        step.status = WorkflowStatus.SUCCEEDED.value
        step.output_reference = {
            "decision": "APPROVED",
            "reviewer_id": str(reviewer_id),
            "notes": notes,
        }
        step.completed_at = now
        run.status = WorkflowStatus.RUNNING.value
        _record_event(
            db,
            run_id=run.id,
            step_id=step.id,
            event_type="approval.completed",
            payload={"step_key": step_key, "decision": "APPROVED"},
        )
        await _unlock_ready_steps(db, run)
    else:
        validate_step_transition(step.status, WorkflowStatus.FAILED.value)
        step.status = WorkflowStatus.FAILED.value
        step.error = {"code": "APPROVAL_REJECTED", "message": notes or "Rejected by reviewer"}
        step.completed_at = now
        _record_event(
            db,
            run_id=run.id,
            step_id=step.id,
            event_type="approval.rejected",
            payload={"step_key": step_key, "notes": notes},
        )
        _evaluate_run_completion(db, run, run.steps)

    await db.commit()
    return await get_workflow_run(db, workspace_id, run.id)


async def pause_workflow_run(db: AsyncSession, workspace_id: UUID, run_id: UUID) -> WorkflowRun:
    run = await get_workflow_run(db, workspace_id, run_id)
    if run.status in TERMINAL_STATES:
        raise AppError(
            "WORKFLOW_TERMINAL", "Cannot pause a completed or cancelled workflow.", status_code=409
        )
    run.status = WorkflowStatus.PAUSED.value
    for step in run.steps:
        if step.status in {
            WorkflowStatus.PENDING.value,
            WorkflowStatus.READY.value,
            WorkflowStatus.RETRY_WAIT.value,
        }:
            step.status = WorkflowStatus.PAUSED.value
    _record_event(db, run_id=run.id, step_id=None, event_type="workflow.paused", payload={})
    await db.commit()
    return await get_workflow_run(db, workspace_id, run_id)


async def resume_workflow_run(db: AsyncSession, workspace_id: UUID, run_id: UUID) -> WorkflowRun:
    run = await get_workflow_run(db, workspace_id, run_id)
    if run.status != WorkflowStatus.PAUSED.value:
        raise AppError("WORKFLOW_NOT_PAUSED", "Workflow run is not paused.", status_code=409)
    run.status = WorkflowStatus.RUNNING.value
    for step in run.steps:
        if step.status == WorkflowStatus.PAUSED.value:
            # Put paused steps back to PENDING and let _unlock_ready_steps re-evaluate dependencies cleanly.
            step.status = WorkflowStatus.PENDING.value
    await db.flush()
    await _unlock_ready_steps(db, run)
    _record_event(db, run_id=run.id, step_id=None, event_type="workflow.resumed", payload={})
    await db.commit()
    return await get_workflow_run(db, workspace_id, run_id)


async def cancel_workflow_run(db: AsyncSession, workspace_id: UUID, run_id: UUID) -> WorkflowRun:
    run = await get_workflow_run(db, workspace_id, run_id)
    if run.status in {WorkflowStatus.SUCCEEDED.value, WorkflowStatus.CANCELLED.value}:
        raise AppError(
            "WORKFLOW_TERMINAL", "Cannot cancel an already finished or cancelled run.", status_code=409
        )
    now = datetime.now(UTC)
    run.status = WorkflowStatus.CANCELLED.value
    run.completed_at = now
    for step in run.steps:
        if step.status not in TERMINAL_STATES:
            step.status = WorkflowStatus.CANCELLED.value
            step.completed_at = now
    _record_event(db, run_id=run.id, step_id=None, event_type="workflow.cancelled", payload={})
    await db.commit()
    return await get_workflow_run(db, workspace_id, run_id)


async def list_workflow_events(db: AsyncSession, workspace_id: UUID, run_id: UUID) -> list[WorkflowEvent]:
    await get_workflow_run(db, workspace_id, run_id)
    return list(
        (
            await db.scalars(
                select(WorkflowEvent)
                .where(WorkflowEvent.workflow_run_id == run_id)
                .order_by(WorkflowEvent.created_at.asc())
            )
        ).all()
    )
