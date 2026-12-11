"""Content job management supporting AI opportunities and User Custom Concept Briefs."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.modules.brand_dna.models import BrandDnaVersion
from app.modules.channels.models import Channel
from app.modules.content.models import ContentJob
from app.modules.opportunities.models import ContentOpportunity
from app.modules.strategy.service import ensure_active_strategy


async def _resolve_channel_versions(
    db: AsyncSession, workspace_id: UUID, channel_id: UUID
) -> tuple[Channel, BrandDnaVersion, UUID]:
    channel = await db.scalar(
        select(Channel).where(Channel.id == channel_id, Channel.workspace_id == workspace_id)
    )
    if not channel:
        raise AppError("CHANNEL_NOT_FOUND", "Channel not found in workspace.", status_code=404)
    if channel.status == "ARCHIVED":
        raise AppError(
            "CHANNEL_ARCHIVED",
            "Archived channels cannot receive new production jobs without reactivation.",
            status_code=400,
        )
    brand_dna = await db.scalar(
        select(BrandDnaVersion)
        .where(BrandDnaVersion.channel_id == channel.id)
        .order_by(BrandDnaVersion.version_number.desc())
        .limit(1)
    )
    if not brand_dna:
        raise AppError("BRAND_DNA_NOT_FOUND", "Channel is missing a Brand DNA version.", status_code=400)
    strategy = await ensure_active_strategy(db, channel)
    return channel, brand_dna, strategy.id


async def create_content_job_from_opportunity(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    opportunity_id: UUID,
    stream_type: str | None = None,
) -> ContentJob:
    opp = await db.scalar(
        select(ContentOpportunity).where(
            ContentOpportunity.id == opportunity_id,
            ContentOpportunity.workspace_id == workspace_id,
        )
    )
    if not opp:
        raise AppError("OPPORTUNITY_NOT_FOUND", "Opportunity not found.", status_code=404)
    if opp.eligibility_blocked:
        raise AppError(
            "ELIGIBILITY_BLOCKED", "Blocked opportunities cannot start production.", status_code=400
        )

    opp.status = "APPROVED"
    _, brand_dna, strategy_id = await _resolve_channel_versions(db, workspace_id, opp.channel_id)
    resolved_stream = stream_type or opp.recommended_format
    fmt = "16:9" if resolved_stream == "longform_5m" else "9:16"
    dur = 300 if resolved_stream == "longform_5m" else 40

    job = ContentJob(
        workspace_id=workspace_id,
        channel_id=opp.channel_id,
        opportunity_id=opp.id,
        brand_dna_version_id=brand_dna.id,
        strategy_version_id=strategy_id,
        stream_type=resolved_stream,
        input_mode="ai_opportunity",
        title=opp.topic[:300],
        format=fmt,
        target_duration_sec=dur,
        status="TOPIC_APPROVED",
    )
    db.add(job)
    await db.commit()
    await db.refresh(job)
    return job


async def create_content_job_from_concept(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    channel_id: UUID,
    concept_prompt: str,
    title: str | None = None,
    stream_type: str = "longform_5m",
) -> ContentJob:
    """Create a production job directly from a user's free-text Custom Concept Brief."""
    _, brand_dna, strategy_id = await _resolve_channel_versions(db, workspace_id, channel_id)
    fmt = "16:9" if stream_type == "longform_5m" else "9:16"
    dur = 300 if stream_type == "longform_5m" else 40
    resolved_title = (title or concept_prompt.strip().splitlines()[0])[:300]

    job = ContentJob(
        workspace_id=workspace_id,
        channel_id=channel_id,
        brand_dna_version_id=brand_dna.id,
        strategy_version_id=strategy_id,
        stream_type=stream_type,
        input_mode="user_concept",
        user_concept_prompt=concept_prompt,
        title=resolved_title,
        format=fmt,
        target_duration_sec=dur,
        status="TOPIC_APPROVED",
    )
    db.add(job)
    await db.commit()
    await db.refresh(job)
    return job


async def list_content_jobs(
    db: AsyncSession, workspace_id: UUID, channel_id: UUID | None = None
) -> list[ContentJob]:
    stmt = (
        select(ContentJob)
        .where(ContentJob.workspace_id == workspace_id)
        .order_by(ContentJob.created_at.desc())
    )
    if channel_id:
        stmt = stmt.where(ContentJob.channel_id == channel_id)
    return list((await db.scalars(stmt)).all())


async def get_content_job(db: AsyncSession, workspace_id: UUID, content_job_id: UUID) -> ContentJob:
    job = await db.scalar(
        select(ContentJob).where(
            ContentJob.id == content_job_id,
            ContentJob.workspace_id == workspace_id,
        )
    )
    if not job:
        raise AppError("CONTENT_JOB_NOT_FOUND", "Content job not found.", status_code=404)
    return job
