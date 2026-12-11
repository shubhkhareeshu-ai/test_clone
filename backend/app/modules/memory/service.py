"""Four-type memory storage, scoped retrieval, and lifecycle management."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import AppError
from app.modules.intelligence.sanitizer import token_jaccard_similarity
from app.modules.memory.models import MemoryEvidence, MemoryItem

VALID_MEMORY_TYPES = {"episodic", "semantic", "procedural", "channel"}
VALID_MEMORY_STATUSES = {"ACTIVE", "REVIEW_REQUIRED", "OUTDATED", "CONTRADICTED", "ARCHIVED"}


def _as_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt


async def store_memory_item(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    channel_id: UUID | None,
    memory_type: str,
    category: str,
    content: str,
    confidence: float = 0.75,
    evidence_quality: float = 0.75,
    source_reference: dict[str, Any] | None = None,
    evidences: list[tuple[str, str]] | None = None,
) -> MemoryItem:
    if memory_type not in VALID_MEMORY_TYPES:
        raise AppError("INVALID_MEMORY_TYPE", f"Unsupported memory type '{memory_type}'.")

    item = MemoryItem(
        workspace_id=workspace_id,
        channel_id=channel_id,
        memory_type=memory_type,
        category=category,
        content=content,
        confidence=confidence,
        evidence_quality=evidence_quality,
        status="ACTIVE",
        source_reference=source_reference or {},
    )
    db.add(item)
    await db.flush()

    for ev_type, ev_ref in evidences or []:
        db.add(
            MemoryEvidence(
                memory_item_id=item.id,
                evidence_type=ev_type,
                evidence_reference=ev_ref[:500],
            )
        )

    await db.commit()
    return await get_memory_item(db, workspace_id, item.id)


async def get_memory_item(db: AsyncSession, workspace_id: UUID, memory_id: UUID) -> MemoryItem:
    item = await db.scalar(
        select(MemoryItem)
        .options(selectinload(MemoryItem.evidences))
        .where(MemoryItem.id == memory_id, MemoryItem.workspace_id == workspace_id)
    )
    if not item:
        raise AppError("MEMORY_NOT_FOUND", "Memory item not found.", status_code=404)
    return item


async def retrieve_memories(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    channel_id: UUID,
    query: str,
    memory_types: list[str] | None = None,
    include_global: bool = False,
    include_flagged: bool = False,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """Retrieve memories respecting strict channel isolation & Section 10.3 scoring."""
    stmt = (
        select(MemoryItem)
        .options(selectinload(MemoryItem.evidences))
        .where(MemoryItem.workspace_id == workspace_id)
    )
    if include_global:
        stmt = stmt.where(
            or_(
                MemoryItem.channel_id == channel_id,
                MemoryItem.channel_id.is_(None),
            )
        )
    else:
        stmt = stmt.where(MemoryItem.channel_id == channel_id)

    if memory_types:
        stmt = stmt.where(MemoryItem.memory_type.in_(memory_types))
    if not include_flagged:
        stmt = stmt.where(MemoryItem.status == "ACTIVE")
    else:
        stmt = stmt.where(MemoryItem.status != "ARCHIVED")

    candidates = list((await db.scalars(stmt)).all())
    now = datetime.now(UTC)

    scored: list[dict[str, Any]] = []
    for item in candidates:
        sem_sim = token_jaccard_similarity(query, item.content)
        ch_rel = 1.0 if item.channel_id == channel_id else 0.4
        age_days = max(0.0, (now - _as_utc(item.created_at)).total_seconds() / 86400.0)
        freshness = max(0.1, 1.0 - min(1.0, age_days / 180.0))

        # Section 10.3 composite score
        composite = round(
            (0.35 * sem_sim)
            + (0.25 * ch_rel)
            + (0.20 * item.evidence_quality)
            + (0.10 * freshness)
            + (0.10 * item.confidence),
            4,
        )
        scored.append(
            {
                "id": str(item.id),
                "channel_id": str(item.channel_id) if item.channel_id else None,
                "memory_type": item.memory_type,
                "category": item.category,
                "content": item.content,
                "status": item.status,
                "flagged": item.status in {"REVIEW_REQUIRED", "OUTDATED", "CONTRADICTED"},
                "score": composite,
                "confidence": item.confidence,
                "evidence_quality": item.evidence_quality,
                "source_reference": item.source_reference,
                "evidences": [
                    {"evidence_type": e.evidence_type, "evidence_reference": e.evidence_reference}
                    for e in item.evidences
                ],
            }
        )

    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored[:limit]


async def update_memory_lifecycle(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    memory_id: UUID,
    target_status: str,
) -> MemoryItem:
    if target_status not in VALID_MEMORY_STATUSES:
        raise AppError("INVALID_MEMORY_STATUS", f"Unsupported memory status '{target_status}'.")
    item = await get_memory_item(db, workspace_id, memory_id)
    item.status = target_status
    item.version += 1
    item.review_at = datetime.now(UTC)
    await db.commit()
    return await get_memory_item(db, workspace_id, item.id)
