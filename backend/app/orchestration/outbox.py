"""Transactional outbox helper and dispatcher."""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.workflows.models import OutboxEvent
from app.orchestration.event_bus import WorkflowEventBus, event_bus


def enqueue_outbox_event(
    db: AsyncSession,
    *,
    event_type: str,
    aggregate_id: str,
    payload: dict[str, Any],
) -> OutboxEvent:
    """Stage an outbox event within the caller's active database transaction."""
    record = OutboxEvent(
        event_type=event_type,
        aggregate_id=aggregate_id,
        payload=payload,
        status="PENDING",
    )
    db.add(record)
    return record


async def dispatch_pending_outbox(
    db: AsyncSession,
    bus: WorkflowEventBus = event_bus,
    limit: int = 100,
) -> int:
    """Publish pending outbox events to the event bus and mark them PUBLISHED."""
    rows = (
        await db.scalars(
            select(OutboxEvent)
            .where(OutboxEvent.status == "PENDING")
            .order_by(OutboxEvent.created_at.asc())
            .limit(limit)
        )
    ).all()

    if not rows:
        return 0

    now = datetime.now(UTC)
    for row in rows:
        row.attempts += 1
        await bus.publish(
            row.aggregate_id,
            {
                "event_id": str(row.id),
                "event_type": row.event_type,
                "aggregate_id": row.aggregate_id,
                "payload": row.payload,
                "occurred_at": now.isoformat(),
            },
        )
        row.status = "PUBLISHED"
        row.published_at = now

    await db.commit()
    return len(rows)
