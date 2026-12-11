"""Brand DNA versioning and dynamic genre-switch business logic."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.modules.brand_dna.models import BrandDnaVersion
from app.modules.brand_dna.schemas import (
    BrandDnaProfile,
    BrandDnaVersionOut,
    CreateBrandDnaVersionRequest,
    GenreSwitchRequest,
)
from app.modules.channels.models import Channel
from app.modules.users.audit_models import AuditLog


def _to_out(ver: BrandDnaVersion) -> BrandDnaVersionOut:
    return BrandDnaVersionOut(
        id=ver.id,
        channel_id=ver.channel_id,
        version_number=ver.version_number,
        genre_topic=ver.genre_topic,
        profile=ver.profile,
        effective_from=ver.effective_from,
        created_by=ver.created_by,
        created_at=ver.created_at,
    )


async def _get_channel_in_workspace(db: AsyncSession, workspace_id: UUID, channel_id: UUID) -> Channel:
    channel = await db.scalar(
        select(Channel).where(Channel.id == channel_id, Channel.workspace_id == workspace_id)
    )
    if not channel:
        raise AppError("CHANNEL_NOT_FOUND", "Channel not found in this workspace.", status_code=404)
    return channel


async def get_latest_brand_dna(db: AsyncSession, workspace_id: UUID, channel_id: UUID) -> BrandDnaVersionOut:
    await _get_channel_in_workspace(db, workspace_id, channel_id)
    latest = await db.scalar(
        select(BrandDnaVersion)
        .where(BrandDnaVersion.channel_id == channel_id)
        .order_by(BrandDnaVersion.version_number.desc())
        .limit(1)
    )
    if not latest:
        raise AppError(
            "BRAND_DNA_NOT_FOUND", "No Brand DNA versions exist for this channel.", status_code=404
        )
    return _to_out(latest)


async def list_brand_dna_versions(
    db: AsyncSession, workspace_id: UUID, channel_id: UUID
) -> list[BrandDnaVersionOut]:
    await _get_channel_in_workspace(db, workspace_id, channel_id)
    rows = (
        await db.scalars(
            select(BrandDnaVersion)
            .where(BrandDnaVersion.channel_id == channel_id)
            .order_by(BrandDnaVersion.version_number.desc())
        )
    ).all()
    return [_to_out(v) for v in rows]


async def create_brand_dna_version(
    db: AsyncSession,
    workspace_id: UUID,
    channel_id: UUID,
    user_id: UUID,
    payload: CreateBrandDnaVersionRequest,
) -> BrandDnaVersionOut:
    channel = await _get_channel_in_workspace(db, workspace_id, channel_id)
    max_ver = await db.scalar(
        select(func.coalesce(func.max(BrandDnaVersion.version_number), 0)).where(
            BrandDnaVersion.channel_id == channel_id
        )
    )
    next_ver = int(max_ver or 0) + 1
    now = datetime.now(UTC)

    version = BrandDnaVersion(
        channel_id=channel.id,
        version_number=next_ver,
        genre_topic=payload.genre_topic,
        profile=payload.profile.model_dump(),
        effective_from=now,
        created_by=user_id,
    )
    channel.current_genre = payload.genre_topic
    db.add(version)
    db.add(
        AuditLog(
            actor_type="user",
            actor_id=str(user_id),
            action="brand_dna.version_created",
            resource_type="channel",
            resource_id=str(channel.id),
            details={"version_number": next_ver, "genre_topic": payload.genre_topic},
        )
    )
    await db.commit()
    await db.refresh(version)
    return _to_out(version)


async def switch_channel_genre(
    db: AsyncSession,
    workspace_id: UUID,
    channel_id: UUID,
    user_id: UUID,
    payload: GenreSwitchRequest,
) -> BrandDnaVersionOut:
    channel = await _get_channel_in_workspace(db, workspace_id, channel_id)
    latest = await db.scalar(
        select(BrandDnaVersion)
        .where(BrandDnaVersion.channel_id == channel_id)
        .order_by(BrandDnaVersion.version_number.desc())
        .limit(1)
    )
    base_profile = dict(latest.profile) if latest else BrandDnaProfile().model_dump()
    old_genre = channel.current_genre

    base_profile["niche"] = payload.new_genre
    if payload.sub_niches:
        base_profile["sub_niches"] = payload.sub_niches
    base_profile["genre_transition"] = {
        "previous_genre": old_genre,
        "retain_style_memory": payload.retain_style_memory,
        "reason": payload.reason,
    }

    next_ver = (latest.version_number if latest else 0) + 1
    now = datetime.now(UTC)
    version = BrandDnaVersion(
        channel_id=channel.id,
        version_number=next_ver,
        genre_topic=payload.new_genre,
        profile=base_profile,
        effective_from=now,
        created_by=user_id,
    )
    channel.current_genre = payload.new_genre
    db.add(version)
    db.add(
        AuditLog(
            actor_type="user",
            actor_id=str(user_id),
            action="channel.genre_switched",
            resource_type="channel",
            resource_id=str(channel.id),
            details={
                "old_genre": old_genre,
                "new_genre": payload.new_genre,
                "retain_style_memory": payload.retain_style_memory,
                "version_number": next_ver,
            },
        )
    )
    await db.commit()
    await db.refresh(version)
    return _to_out(version)
