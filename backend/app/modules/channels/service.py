"""Channel and encrypted OAuth account management service."""

import json
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import AppError
from app.core.security import CredentialCipher
from app.modules.brand_dna.models import BrandDnaVersion
from app.modules.brand_dna.schemas import BrandDnaProfile
from app.modules.channels.models import Channel, ConnectedAccount
from app.modules.channels.schemas import (
    ChannelCreateRequest,
    ChannelOut,
    ChannelUpdateRequest,
    ConnectAccountRequest,
    ConnectedAccountOut,
)
from app.modules.users.audit_models import AuditLog


def _account_to_out(acc: ConnectedAccount) -> ConnectedAccountOut:
    return ConnectedAccountOut(
        id=acc.id,
        workspace_id=acc.workspace_id,
        channel_id=acc.channel_id,
        platform=acc.platform,
        external_account_id=acc.external_account_id,
        display_name=acc.display_name,
        token_expires_at=acc.token_expires_at,
        daily_quota_used=acc.daily_quota_used,
        quota_reset_at=acc.quota_reset_at,
        status=acc.status,
        created_at=acc.created_at,
    )


def _channel_to_out(ch: Channel) -> ChannelOut:
    return ChannelOut(
        id=ch.id,
        workspace_id=ch.workspace_id,
        name=ch.name,
        primary_platform_group=ch.primary_platform_group,
        current_genre=ch.current_genre,
        approval_policies=ch.approval_policies,
        schedule_config=ch.schedule_config,
        daily_budget_usd=ch.daily_budget_usd,
        status=ch.status,
        created_at=ch.created_at,
        connected_accounts=[_account_to_out(a) for a in ch.connected_accounts],
    )


async def list_channels(db: AsyncSession, workspace_id: UUID) -> list[ChannelOut]:
    stmt = (
        select(Channel)
        .options(selectinload(Channel.connected_accounts))
        .where(Channel.workspace_id == workspace_id)
        .order_by(Channel.created_at.desc())
    )
    rows = (await db.scalars(stmt)).all()
    return [_channel_to_out(c) for c in rows]


async def get_channel(db: AsyncSession, workspace_id: UUID, channel_id: UUID) -> ChannelOut:
    stmt = (
        select(Channel)
        .options(selectinload(Channel.connected_accounts))
        .where(Channel.id == channel_id, Channel.workspace_id == workspace_id)
    )
    channel = await db.scalar(stmt)
    if not channel:
        raise AppError("CHANNEL_NOT_FOUND", "Channel not found in this workspace.", status_code=404)
    return _channel_to_out(channel)


async def create_channel(
    db: AsyncSession,
    workspace_id: UUID,
    user_id: UUID,
    payload: ChannelCreateRequest,
) -> ChannelOut:
    now = datetime.now(UTC)
    channel = Channel(
        workspace_id=workspace_id,
        name=payload.name,
        primary_platform_group=payload.primary_platform_group,
        current_genre=payload.current_genre,
        approval_policies=payload.approval_policies.model_dump(),
        schedule_config=payload.schedule_config.model_dump(),
        daily_budget_usd=payload.daily_budget_usd,
        status="ACTIVE",
    )
    db.add(channel)
    await db.flush()

    dna_profile = (payload.initial_brand_dna or BrandDnaProfile(niche=payload.current_genre)).model_dump()
    if not dna_profile.get("niche"):
        dna_profile["niche"] = payload.current_genre

    db.add(
        BrandDnaVersion(
            channel_id=channel.id,
            version_number=1,
            genre_topic=payload.current_genre,
            profile=dna_profile,
            effective_from=now,
            created_by=user_id,
        )
    )
    db.add(
        AuditLog(
            actor_type="user",
            actor_id=str(user_id),
            action="channel.created",
            resource_type="channel",
            resource_id=str(channel.id),
            details={"name": channel.name, "genre": channel.current_genre},
        )
    )
    await db.commit()
    return await get_channel(db, workspace_id, channel.id)


async def update_channel(
    db: AsyncSession,
    workspace_id: UUID,
    channel_id: UUID,
    user_id: UUID,
    payload: ChannelUpdateRequest,
) -> ChannelOut:
    channel = await db.scalar(
        select(Channel).where(Channel.id == channel_id, Channel.workspace_id == workspace_id)
    )
    if not channel:
        raise AppError("CHANNEL_NOT_FOUND", "Channel not found in this workspace.", status_code=404)

    changes: dict[str, str] = {}
    if payload.name is not None:
        channel.name = payload.name
        changes["name"] = payload.name
    if payload.primary_platform_group is not None:
        channel.primary_platform_group = payload.primary_platform_group
    if payload.approval_policies is not None:
        channel.approval_policies = payload.approval_policies.model_dump()
        changes["approval_policies"] = "updated"
    if payload.schedule_config is not None:
        channel.schedule_config = payload.schedule_config.model_dump()
        changes["schedule_config"] = "updated"
    if payload.daily_budget_usd is not None:
        channel.daily_budget_usd = payload.daily_budget_usd
        changes["daily_budget_usd"] = str(payload.daily_budget_usd)
    if payload.status is not None:
        channel.status = payload.status
        changes["status"] = payload.status

    db.add(
        AuditLog(
            actor_type="user",
            actor_id=str(user_id),
            action="channel.updated",
            resource_type="channel",
            resource_id=str(channel.id),
            details=changes,
        )
    )
    await db.commit()
    return await get_channel(db, workspace_id, channel.id)


async def connect_social_account(
    db: AsyncSession,
    workspace_id: UUID,
    user_id: UUID,
    payload: ConnectAccountRequest,
) -> ConnectedAccountOut:
    channel = await db.scalar(
        select(Channel).where(Channel.id == payload.channel_id, Channel.workspace_id == workspace_id)
    )
    if not channel:
        raise AppError("CHANNEL_NOT_FOUND", "Channel not found in this workspace.", status_code=404)
    if channel.status == "ARCHIVED":
        raise AppError("CHANNEL_ARCHIVED", "Cannot connect accounts to an archived channel.", status_code=400)

    cipher = CredentialCipher()
    secret_blob = cipher.encrypt(
        json.dumps(
            {
                "access_token": payload.access_token,
                "refresh_token": payload.refresh_token,
            }
        )
    )
    account = ConnectedAccount(
        workspace_id=workspace_id,
        channel_id=channel.id,
        platform=payload.platform,
        external_account_id=payload.external_account_id,
        display_name=payload.display_name or payload.external_account_id,
        encrypted_credentials=secret_blob,
        token_expires_at=payload.token_expires_at,
        status="CONNECTED",
    )
    db.add(account)
    await db.flush()
    db.add(
        AuditLog(
            actor_type="user",
            actor_id=str(user_id),
            action="account.connected",
            resource_type="connected_account",
            resource_id=str(account.id),
            details={"platform": payload.platform, "channel_id": str(channel.id)},
        )
    )
    await db.commit()
    await db.refresh(account)
    return _account_to_out(account)


async def list_connected_accounts(db: AsyncSession, workspace_id: UUID) -> list[ConnectedAccountOut]:
    rows = (
        await db.scalars(
            select(ConnectedAccount)
            .where(ConnectedAccount.workspace_id == workspace_id)
            .order_by(ConnectedAccount.created_at.desc())
        )
    ).all()
    return [_account_to_out(a) for a in rows]


async def disconnect_social_account(
    db: AsyncSession, workspace_id: UUID, account_id: UUID, user_id: UUID
) -> None:
    account = await db.scalar(
        select(ConnectedAccount).where(
            ConnectedAccount.id == account_id,
            ConnectedAccount.workspace_id == workspace_id,
        )
    )
    if not account:
        raise AppError("ACCOUNT_NOT_FOUND", "Connected account not found.", status_code=404)

    db.add(
        AuditLog(
            actor_type="user",
            actor_id=str(user_id),
            action="account.revoked",
            resource_type="connected_account",
            resource_id=str(account.id),
            details={"platform": account.platform},
        )
    )
    await db.delete(account)
    await db.commit()
