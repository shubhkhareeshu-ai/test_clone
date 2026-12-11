"""Worker lease heartbeat, expired-lease crash recovery, and retry promotion."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.workflows.models import WorkflowRun, WorkflowStep
from app.orchestration.engine import _as_utc, _evaluate_run_completion, _record_event
from app.orchestration.state_machine import WorkflowStatus, validate_step_transition


async def heartbeat_step(
    db: AsyncSession,
    *,
    step_id: UUID,
    worker_id: str,
    lease_seconds: int = 120,
) -> bool:
    """Extend lease expiry for an actively running worker step."""
    step = await db.scalar(select(WorkflowStep).where(WorkflowStep.id == step_id))
    if not step or step.status != WorkflowStatus.RUNNING.value or step.worker_id != worker_id:
        return False
    now = datetime.now(UTC)
    step.heartbeat_at = now
    step.lease_expires_at = now + timedelta(seconds=lease_seconds)
    await db.commit()
    return True


async def reclaim_expired_leases(db: AsyncSession) -> int:
    """Recover RUNNING steps whose worker lease has expired without touching SUCCEEDED steps."""
    now = datetime.now(UTC)
    running_steps = (
        await db.scalars(
            select(WorkflowStep).where(
                WorkflowStep.status == WorkflowStatus.RUNNING.value,
                WorkflowStep.lease_expires_at.is_not(None),
            )
        )
    ).all()

    recovered = 0
    for step in running_steps:
        if step.lease_expires_at is None or _as_utc(step.lease_expires_at) > now:
            continue

        if step.attempt_number >= step.max_attempts:
            validate_step_transition(step.status, WorkflowStatus.FAILED.value)
            step.status = WorkflowStatus.FAILED.value
            step.error = {
                "code": "LEASE_EXPIRED_MAX_ATTEMPTS",
                "message": f"Worker '{step.worker_id}' lost lease at max attempts.",
            }
            event_type = "step.lease_expired_failed"
        else:
            validate_step_transition(step.status, WorkflowStatus.READY.value)
            step.status = WorkflowStatus.READY.value
            event_type = "step.lease_recovered"

        old_worker = step.worker_id
        step.worker_id = None
        step.lease_expires_at = None
        _record_event(
            db,
            run_id=step.workflow_run_id,
            step_id=step.id,
            event_type=event_type,
            payload={"step_key": step.step_key, "previous_worker": old_worker},
        )
        run = await db.scalar(
            select(WorkflowRun)
            .options(selectinload(WorkflowRun.steps))
            .where(WorkflowRun.id == step.workflow_run_id)
        )
        if run:
            _evaluate_run_completion(db, run, run.steps)
        recovered += 1

    if recovered:
        await db.commit()
    return recovered


async def promote_due_retries(db: AsyncSession) -> int:
    """Move RETRY_WAIT steps whose next_retry_at has arrived back to READY."""
    now = datetime.now(UTC)
    waiting = (
        await db.scalars(select(WorkflowStep).where(WorkflowStep.status == WorkflowStatus.RETRY_WAIT.value))
    ).all()

    promoted = 0
    for step in waiting:
        if step.next_retry_at is not None and _as_utc(step.next_retry_at) > now:
            continue
        validate_step_transition(step.status, WorkflowStatus.READY.value)
        step.status = WorkflowStatus.READY.value
        step.next_retry_at = None
        _record_event(
            db,
            run_id=step.workflow_run_id,
            step_id=step.id,
            event_type="step.retry_ready",
            payload={"step_key": step.step_key, "attempt_number": step.attempt_number},
        )
        promoted += 1

    if promoted:
        await db.commit()
    return promoted
