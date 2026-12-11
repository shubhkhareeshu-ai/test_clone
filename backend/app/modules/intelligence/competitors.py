"""Competitor and public creator pattern intelligence service."""

from collections import Counter
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.modules.channels.models import Channel
from app.modules.intelligence.models import CompetitorSource, IntelligenceObservation
from app.modules.intelligence.sanitizer import sanitize_external_text


async def register_competitor(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    channel_id: UUID,
    platform: str,
    creator_identifier: str,
    display_name: str,
) -> CompetitorSource:
    channel = await db.scalar(
        select(Channel).where(Channel.id == channel_id, Channel.workspace_id == workspace_id)
    )
    if not channel:
        raise AppError("CHANNEL_NOT_FOUND", "Channel not found in workspace.", status_code=404)

    comp = CompetitorSource(
        workspace_id=workspace_id,
        channel_id=channel_id,
        platform=platform,
        creator_identifier=creator_identifier,
        display_name=display_name,
        status="ACTIVE",
    )
    db.add(comp)
    await db.commit()
    await db.refresh(comp)
    return comp


async def list_competitors(db: AsyncSession, workspace_id: UUID) -> list[CompetitorSource]:
    return list(
        (
            await db.scalars(
                select(CompetitorSource)
                .where(CompetitorSource.workspace_id == workspace_id)
                .order_by(CompetitorSource.created_at.desc())
            )
        ).all()
    )


async def analyze_competitor_public_videos(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    competitor_id: UUID,
    public_videos: list[dict[str, Any]],
    observation_period: str = "last_30_days",
) -> IntelligenceObservation:
    """Analyze public creator patterns while explicitly marking private metrics UNAVAILABLE."""
    comp = await db.scalar(
        select(CompetitorSource).where(
            CompetitorSource.id == competitor_id,
            CompetitorSource.workspace_id == workspace_id,
        )
    )
    if not comp:
        raise AppError("COMPETITOR_NOT_FOUND", "Competitor source not found.", status_code=404)

    keyword_counter: Counter[str] = Counter()
    format_counter: Counter[str] = Counter()
    durations: list[int] = []
    source_urls: list[str] = []

    for vid in public_videos:
        title = sanitize_external_text(str(vid.get("title", "")))
        for word in title.lower().split():
            clean = "".join(ch for ch in word if ch.isalnum())
            if len(clean) >= 4:
                keyword_counter[clean] += 1
        dur = int(vid.get("duration_sec", 0))
        if dur > 0:
            durations.append(dur)
            format_counter["short_vertical" if dur <= 60 else "longform"] += 1
        if vid.get("url"):
            source_urls.append(str(vid["url"]))

    avg_duration = round(sum(durations) / len(durations), 1) if durations else None
    patterns = {
        "videos_observed": len(public_videos),
        "repeated_themes": [word for word, _ in keyword_counter.most_common(6)],
        "format_distribution": dict(format_counter),
        "average_duration_sec": avg_duration,
        "content_gaps": ["Deep-dive comparisons and actionable step-by-step breakdowns"],
        "policy_note": "Abstract pattern analysis only; no scripts or branding reproduced.",
    }
    data_availability = {
        "public_titles": "AVAILABLE" if public_videos else "UNAVAILABLE",
        "public_durations": "AVAILABLE" if durations else "UNAVAILABLE",
        "ctr": "UNAVAILABLE",
        "audience_retention": "UNAVAILABLE",
        "watch_time": "UNAVAILABLE",
        "private_demographics": "UNAVAILABLE",
    }

    now = datetime.now(UTC)
    obs = IntelligenceObservation(
        competitor_source_id=comp.id,
        channel_id=comp.channel_id,
        observation_period=observation_period,
        patterns=patterns,
        data_availability=data_availability,
        sources=source_urls,
    )
    comp.last_observed_at = now
    db.add(obs)
    await db.commit()
    await db.refresh(obs)
    return obs
