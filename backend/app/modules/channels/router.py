"""Channels and connected social accounts API routes."""

from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import WorkspaceContext, require_role
from app.core.database import get_db
from app.core.permissions import WorkspaceRole
from app.core.responses import success_response
from app.modules.channels.schemas import (
    ChannelCreateRequest,
    ChannelUpdateRequest,
    ConnectAccountRequest,
)
from app.modules.channels.service import (
    connect_social_account,
    create_channel,
    disconnect_social_account,
    get_channel,
    list_channels,
    list_connected_accounts,
    update_channel,
)

channels_router = APIRouter(prefix="/channels", tags=["Channels"])
accounts_router = APIRouter(prefix="/accounts", tags=["Connected Accounts"])


@channels_router.get("")
async def get_channels(
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.VIEWER)),
    db: AsyncSession = Depends(get_db),
):
    items = await list_channels(db, ctx.workspace_id)
    return success_response([c.model_dump(mode="json") for c in items])


@channels_router.post("", status_code=status.HTTP_201_CREATED)
async def post_channel(
    payload: ChannelCreateRequest,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.EDITOR)),
    db: AsyncSession = Depends(get_db),
):
    channel = await create_channel(db, ctx.workspace_id, ctx.user.id, payload)
    return success_response(channel.model_dump(mode="json"))


@channels_router.get("/{channel_id}")
async def get_channel_detail(
    channel_id: UUID,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.VIEWER)),
    db: AsyncSession = Depends(get_db),
):
    channel = await get_channel(db, ctx.workspace_id, channel_id)
    return success_response(channel.model_dump(mode="json"))


@channels_router.patch("/{channel_id}")
async def patch_channel(
    channel_id: UUID,
    payload: ChannelUpdateRequest,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.EDITOR)),
    db: AsyncSession = Depends(get_db),
):
    channel = await update_channel(db, ctx.workspace_id, channel_id, ctx.user.id, payload)
    return success_response(channel.model_dump(mode="json"))


@accounts_router.get("")
async def get_accounts(
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.VIEWER)),
    db: AsyncSession = Depends(get_db),
):
    accounts = await list_connected_accounts(db, ctx.workspace_id)
    return success_response([a.model_dump(mode="json") for a in accounts])


@accounts_router.post("/connect", status_code=status.HTTP_201_CREATED)
async def post_connect_account(
    payload: ConnectAccountRequest,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    account = await connect_social_account(db, ctx.workspace_id, ctx.user.id, payload)
    return success_response(account.model_dump(mode="json"))


@accounts_router.delete("/{account_id}")
async def delete_account(
    account_id: UUID,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    await disconnect_social_account(db, ctx.workspace_id, account_id, ctx.user.id)
    return success_response({"deleted": True, "account_id": str(account_id)})
