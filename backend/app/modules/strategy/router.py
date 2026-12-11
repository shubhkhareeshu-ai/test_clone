"""Channel Strategy versioning and rollback API routes."""

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import WorkspaceContext, require_role
from app.core.database import get_db
from app.core.exceptions import AppError
from app.core.permissions import WorkspaceRole
from app.core.responses import success_response
from app.modules.channels.models import Channel
from app.modules.strategy.models import StrategyVersion
from app.modules.strategy.service import (
    create_strategy_version,
    ensure_active_strategy,
    list_strategy_versions,
    rollback_strategy_version,
)

router = APIRouter(prefix="/channels/{channel_id}/strategy", tags=["Strategy"])


class StrategyCreateRequest(BaseModel):
    strategy: dict[str, Any]
    change_reason: str = Field(min_length=2, max_length=400)


def _strategy_to_dict(s: StrategyVersion) -> dict:
    return {
        "id": str(s.id),
        "channel_id": str(s.channel_id),
        "version_number": s.version_number,
        "strategy": s.strategy,
        "change_reason": s.change_reason,
        "approval_status": s.approval_status,
        "created_at": s.created_at.isoformat(),
    }


async def _get_ws_channel(db: AsyncSession, workspace_id: UUID, channel_id: UUID) -> Channel:
    ch = await db.scalar(
        select(Channel).where(Channel.id == channel_id, Channel.workspace_id == workspace_id)
    )
    if not ch:
        raise AppError("CHANNEL_NOT_FOUND", "Channel not found in workspace.", status_code=404)
    return ch


@router.get("")
async def get_strategy_history(
    channel_id: UUID,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.VIEWER)),
    db: AsyncSession = Depends(get_db),
):
    ch = await _get_ws_channel(db, ctx.workspace_id, channel_id)
    await ensure_active_strategy(db, ch)
    await db.commit()
    versions = await list_strategy_versions(db, channel_id)
    return success_response([_strategy_to_dict(v) for v in versions])


@router.post("/versions", status_code=status.HTTP_201_CREATED)
async def post_strategy_version(
    channel_id: UUID,
    payload: StrategyCreateRequest,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    await _get_ws_channel(db, ctx.workspace_id, channel_id)
    ver = await create_strategy_version(
        db,
        channel_id=channel_id,
        strategy=payload.strategy,
        change_reason=payload.change_reason,
        actor_id=str(ctx.user.id),
    )
    return success_response(_strategy_to_dict(ver))


@router.post("/rollback/{version_number}")
async def post_strategy_rollback(
    channel_id: UUID,
    version_number: int,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    await _get_ws_channel(db, ctx.workspace_id, channel_id)
    ver = await rollback_strategy_version(
        db,
        channel_id=channel_id,
        target_version_number=version_number,
        actor_id=str(ctx.user.id),
    )
    return success_response(_strategy_to_dict(ver))
