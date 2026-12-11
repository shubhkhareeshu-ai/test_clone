"""Base worker execution runtime with idempotency and AgentRun audit logging."""

import asyncio
import hashlib
import json
import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal
from app.modules.workflows.models import AgentRun, WorkflowRun, WorkflowStep
from app.orchestration.engine import claim_next_ready_step, complete_step, fail_step

logger = logging.getLogger(__name__)

StepHandler = Callable[[WorkflowStep, dict[str, Any]], Awaitable[dict[str, Any]]]


class StepExecutionError(Exception):
    """Structured error raised by a step handler for retry/failure classification."""

    def __init__(
        self,
        code: str,
        message: str,
        category: str = "unknown",
        retry_after_seconds: int | None = None,
    ) -> None:
        self.code = code
        self.message = message
        self.category = category
        self.retry_after_seconds = retry_after_seconds
        super().__init__(message)


class StepHandlerRegistry:
    """Registry mapping agent_id keys to async handler functions."""

    def __init__(self) -> None:
        self._handlers: dict[str, StepHandler] = {}

    def register(self, agent_id: str, handler: StepHandler) -> None:
        self._handlers[agent_id] = handler

    def get(self, agent_id: str) -> StepHandler | None:
        return self._handlers.get(agent_id)


async def default_noop_handler(step: WorkflowStep, context: dict[str, Any]) -> dict[str, Any]:
    """Fallback handler useful in skeleton verification before real agent implementations."""
    return {"step_key": step.step_key, "agent_id": step.agent_id, "handled": True}


async def process_one_step(
    db: AsyncSession,
    *,
    worker_id: str,
    registry: StepHandlerRegistry,
    queue_class: str | None = None,
    lease_seconds: int = 120,
) -> WorkflowStep | None:
    """Claim and execute one READY workflow step safely."""
    step = await claim_next_ready_step(
        db,
        worker_id=worker_id,
        queue_class=queue_class,
        lease_seconds=lease_seconds,
    )
    if not step:
        return None

    # Idempotency guard: if an AgentRun already SUCCEEDED for this step, skip re-execution.
    prior_success = await db.scalar(
        select(AgentRun).where(
            AgentRun.workflow_step_id == step.id,
            AgentRun.status == "SUCCEEDED",
        )
    )
    if prior_success:
        return await complete_step(
            db,
            step_id=step.id,
            output_reference=prior_success.output_summary,
        )

    run = await db.scalar(select(WorkflowRun).where(WorkflowRun.id == step.workflow_run_id))
    context = dict(run.context) if run else {}
    handler = registry.get(step.agent_id or "") or default_noop_handler

    payload_bytes = json.dumps({"step": step.step_key, "context": context}, sort_keys=True).encode("utf-8")
    input_hash = hashlib.sha256(payload_bytes).hexdigest()
    started = time.perf_counter()

    try:
        output = await handler(step, context)
        duration_ms = int((time.perf_counter() - started) * 1000)
        db.add(
            AgentRun(
                workflow_step_id=step.id,
                content_job_id=run.content_job_id if run else None,
                agent_id=step.agent_id or step.step_key,
                agent_version="1.0",
                input_hash=input_hash,
                output_summary=output,
                token_usage={},
                duration_ms=duration_ms,
                status="SUCCEEDED",
            )
        )
        await db.flush()
        return await complete_step(
            db,
            step_id=step.id,
            output_reference=output,
            checkpoint_data={"last_completed_attempt": step.attempt_number},
        )
    except StepExecutionError as exc:
        duration_ms = int((time.perf_counter() - started) * 1000)
        db.add(
            AgentRun(
                workflow_step_id=step.id,
                content_job_id=run.content_job_id if run else None,
                agent_id=step.agent_id or step.step_key,
                agent_version="1.0",
                input_hash=input_hash,
                output_summary={"error": exc.code},
                token_usage={},
                duration_ms=duration_ms,
                status="FAILED",
            )
        )
        await db.flush()
        return await fail_step(
            db,
            step_id=step.id,
            error_code=exc.code,
            error_message=exc.message,
            error_category=exc.category,
            retry_after_seconds=exc.retry_after_seconds,
        )
    except Exception as exc:
        duration_ms = int((time.perf_counter() - started) * 1000)
        db.add(
            AgentRun(
                workflow_step_id=step.id,
                content_job_id=run.content_job_id if run else None,
                agent_id=step.agent_id or step.step_key,
                agent_version="1.0",
                input_hash=input_hash,
                output_summary={"error": type(exc).__name__},
                token_usage={},
                duration_ms=duration_ms,
                status="FAILED",
            )
        )
        await db.flush()
        return await fail_step(
            db,
            step_id=step.id,
            error_code="UNHANDLED_EXCEPTION",
            error_message=str(exc),
            error_category="unknown",
        )


class GeneralWorker:
    """Async polling worker for executing queued workflow steps."""

    def __init__(
        self,
        *,
        worker_id: str | None = None,
        queue_class: str | None = None,
        registry: StepHandlerRegistry | None = None,
        poll_interval_sec: float = 1.5,
    ) -> None:
        self.worker_id = worker_id or f"worker-{uuid4().hex[:8]}"
        self.queue_class = queue_class
        self.registry = registry or StepHandlerRegistry()
        self.poll_interval_sec = poll_interval_sec
        self._stop_event = asyncio.Event()

    async def run_forever(self) -> None:
        logger.info("Worker '%s' started (queue=%s).", self.worker_id, self.queue_class or "all")
        while not self._stop_event.is_set():
            did_work = False
            try:
                async with AsyncSessionLocal() as db:
                    step = await process_one_step(
                        db,
                        worker_id=self.worker_id,
                        registry=self.registry,
                        queue_class=self.queue_class,
                    )
                    did_work = step is not None
            except Exception:
                logger.exception("Worker loop error.")
            if not did_work:
                try:
                    await asyncio.wait_for(self._stop_event.wait(), timeout=self.poll_interval_sec)
                except TimeoutError:
                    pass

    def stop(self) -> None:
        self._stop_event.set()


if __name__ == "__main__":
    asyncio.run(GeneralWorker().run_forever())
