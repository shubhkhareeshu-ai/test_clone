"""Versioned channel strategy service with rollback support."""

from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.modules.channels.models import Channel
from app.modules.strategy.models import StrategyVersion
from app.modules.users.audit_models import AuditLog


def default_strategy_payload(genre: str) -> dict[str, Any]:
    return {
        "content_pillars": [genre, "Deep Dives", "Rapid Explainers"],
        "hook_approaches": ["curiosity-gap", "contrarian-fact", "question-hook"],
        "script_structure": {
            "longform_5m": ["hook_15s", "context", "chapter_1", "chapter_2", "chapter_3", "payoff_cta"],
            "short": ["hook_2_5s", "fast_insight", "loop_ending"],
        },
        "duration_preferences": {"longform_5m_sec": 300, "derived_short_sec": 45, "standalone_short_sec": 35},
        "storytelling_preferences": ["curiosity-gap", "documentary", "open-loop"],
        "publishing_preferences": {"best_hours_local": ["18:00", "20:30"]},
    }


async def ensure_active_strategy(db: AsyncSession, channel: Channel) -> StrategyVersion:
    active = await db.scalar(
        select(StrategyVersion)
        .where(StrategyVersion.channel_id == channel.id, StrategyVersion.approval_status == "ACTIVE")
        .order_by(StrategyVersion.version_number.desc())
        .limit(1)
    )
    if active:
        return active

    max_ver = await db.scalar(
        select(func.coalesce(func.max(StrategyVersion.version_number), 0)).where(
            StrategyVersion.channel_id == channel.id
        )
    )
    ver = StrategyVersion(
        channel_id=channel.id,
        version_number=int(max_ver or 0) + 1,
        strategy=default_strategy_payload(channel.current_genre),
        change_reason="Initial baseline strategy",
        approval_status="ACTIVE",
    )
    db.add(ver)
    await db.flush()
    return ver


async def list_strategy_versions(db: AsyncSession, channel_id: UUID) -> list[StrategyVersion]:
    return list(
        (
            await db.scalars(
                select(StrategyVersion)
                .where(StrategyVersion.channel_id == channel_id)
                .order_by(StrategyVersion.version_number.desc())
            )
        ).all()
    )


async def create_strategy_version(
    db: AsyncSession,
    *,
    channel_id: UUID,
    strategy: dict[str, Any],
    change_reason: str,
    origin_learning_id: UUID | None = None,
    actor_id: str = "system",
) -> StrategyVersion:
    current_active = await db.scalars(
        select(StrategyVersion).where(
            StrategyVersion.channel_id == channel_id,
            StrategyVersion.approval_status == "ACTIVE",
        )
    )
    for row in current_active:
        row.approval_status = "SUPERSEDED"

    max_ver = await db.scalar(
        select(func.coalesce(func.max(StrategyVersion.version_number), 0)).where(
            StrategyVersion.channel_id == channel_id
        )
    )
    new_ver = StrategyVersion(
        channel_id=channel_id,
        version_number=int(max_ver or 0) + 1,
        strategy=strategy,
        origin_learning_id=origin_learning_id,
        change_reason=change_reason,
        approval_status="ACTIVE",
    )
    db.add(new_ver)
    db.add(
        AuditLog(
            actor_type="system" if actor_id == "system" else "user",
            actor_id=actor_id,
            action="strategy.version_created",
            resource_type="channel",
            resource_id=str(channel_id),
            details={"version_number": new_ver.version_number, "reason": change_reason},
        )
    )
    await db.commit()
    await db.refresh(new_ver)
    return new_ver


async def rollback_strategy_version(
    db: AsyncSession,
    *,
    channel_id: UUID,
    target_version_number: int,
    actor_id: str,
) -> StrategyVersion:
    target = await db.scalar(
        select(StrategyVersion).where(
            StrategyVersion.channel_id == channel_id,
            StrategyVersion.version_number == target_version_number,
        )
    )
    if not target:
        raise AppError(
            "STRATEGY_VERSION_NOT_FOUND",
            f"Strategy version {target_version_number} not found.",
            status_code=404,
        )

    return await create_strategy_version(
        db,
        channel_id=channel_id,
        strategy=dict(target.strategy),
        change_reason=f"Rollback to strategy v{target_version_number}",
        actor_id=actor_id,
    )
