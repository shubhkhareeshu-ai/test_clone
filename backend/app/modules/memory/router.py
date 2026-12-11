"""Memory storage, scoped retrieval, and lifecycle API routes."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import WorkspaceContext, require_role
from app.core.database import get_db
from app.core.permissions import WorkspaceRole
from app.core.responses import success_response
from app.modules.memory.models import MemoryItem
from app.modules.memory.service import (
    retrieve_memories,
    store_memory_item,
    update_memory_lifecycle,
)

router = APIRouter(prefix="/memory", tags=["Memory"])


class MemoryStoreRequest(BaseModel):
    channel_id: UUID | None = None
    memory_type: Literal["episodic", "semantic", "procedural", "channel"]
    category: str = Field(default="general", max_length=80)
    content: str = Field(min_length=3, max_length=4000)
    confidence: float = Field(default=0.75, ge=0.0, le=1.0)
    evidence_quality: float = Field(default=0.75, ge=0.0, le=1.0)
    evidences: list[tuple[str, str]] = Field(default_factory=list)


class MemoryRetrieveRequest(BaseModel):
    channel_id: UUID
    query: str = Field(min_length=1, max_length=500)
    memory_types: list[str] | None = None
    include_global: bool = False
    include_flagged: bool = False
    limit: int = Field(default=10, ge=1, le=50)


class MemoryLifecycleRequest(BaseModel):
    status: Literal["ACTIVE", "REVIEW_REQUIRED", "OUTDATED", "CONTRADICTED", "ARCHIVED"]


def _mem_to_dict(m: MemoryItem) -> dict:
    return {
        "id": str(m.id),
        "channel_id": str(m.channel_id) if m.channel_id else None,
        "memory_type": m.memory_type,
        "category": m.category,
        "content": m.content,
        "confidence": m.confidence,
        "evidence_quality": m.evidence_quality,
        "status": m.status,
        "version": m.version,
        "created_at": m.created_at.isoformat(),
    }


@router.get("")
async def get_memories(
    channel_id: UUID | None = Query(default=None),
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.VIEWER)),
    db: AsyncSession = Depends(get_db),
):
    stmt = (
        select(MemoryItem)
        .where(MemoryItem.workspace_id == ctx.workspace_id)
        .order_by(MemoryItem.created_at.desc())
    )
    if channel_id:
        stmt = stmt.where(MemoryItem.channel_id == channel_id)
    rows = (await db.scalars(stmt)).all()
    return success_response([_mem_to_dict(m) for m in rows])


@router.post("", status_code=status.HTTP_201_CREATED)
async def post_store_memory(
    payload: MemoryStoreRequest,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.EDITOR)),
    db: AsyncSession = Depends(get_db),
):
    item = await store_memory_item(
        db,
        workspace_id=ctx.workspace_id,
        channel_id=payload.channel_id,
        memory_type=payload.memory_type,
        category=payload.category,
        content=payload.content,
        confidence=payload.confidence,
        evidence_quality=payload.evidence_quality,
        evidences=payload.evidences,
    )
    return success_response(_mem_to_dict(item))


@router.post("/retrieve")
async def post_retrieve_memories(
    payload: MemoryRetrieveRequest,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.VIEWER)),
    db: AsyncSession = Depends(get_db),
):
    results = await retrieve_memories(
        db,
        workspace_id=ctx.workspace_id,
        channel_id=payload.channel_id,
        query=payload.query,
        memory_types=payload.memory_types,
        include_global=payload.include_global,
        include_flagged=payload.include_flagged,
        limit=payload.limit,
    )
    return success_response(results)


@router.post("/{memory_id}/lifecycle")
async def post_memory_lifecycle(
    memory_id: UUID,
    payload: MemoryLifecycleRequest,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.REVIEWER)),
    db: AsyncSession = Depends(get_db),
):
    item = await update_memory_lifecycle(
        db,
        workspace_id=ctx.workspace_id,
        memory_id=memory_id,
        target_status=payload.status,
    )
    return success_response(_mem_to_dict(item))
