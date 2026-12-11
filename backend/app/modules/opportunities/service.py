"""Trend and Content Opportunity discovery, weighted scoring, and eligibility gating."""

from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.modules.brand_dna.models import BrandDnaVersion
from app.modules.channels.models import Channel
from app.modules.content.models import ContentJob
from app.modules.intelligence.models import KnowledgeItem
from app.modules.intelligence.sanitizer import token_jaccard_similarity
from app.modules.opportunities.models import ContentOpportunity

DEFAULT_OPPORTUNITY_WEIGHTS: dict[str, float] = {
    "niche_relevance": 0.25,
    "audience_relevance": 0.20,
    "timeliness": 0.15,
    "originality_potential": 0.15,
    "research_feasibility": 0.10,
    "competition_gap": 0.10,
    "strategic_alignment": 0.05,
}


def compute_weighted_score(components: dict[str, float], weights: dict[str, float] | None = None) -> float:
    w = weights or DEFAULT_OPPORTUNITY_WEIGHTS
    score = 0.0
    for key, weight in w.items():
        val = max(0.0, min(1.0, float(components.get(key, 0.5))))
        score += val * weight
    return round(score * 100.0, 2)


async def discover_opportunities(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    channel_id: UUID,
    weights: dict[str, float] | None = None,
    candidates_override: list[dict[str, Any]] | None = None,
) -> list[ContentOpportunity]:
    """Generate and rank content opportunities from channel intelligence & Brand DNA."""
    channel = await db.scalar(
        select(Channel).where(Channel.id == channel_id, Channel.workspace_id == workspace_id)
    )
    if not channel:
        raise AppError("CHANNEL_NOT_FOUND", "Channel not found in workspace.", status_code=404)
    if channel.status == "ARCHIVED":
        raise AppError(
            "CHANNEL_ARCHIVED", "Archived channels cannot discover opportunities.", status_code=400
        )

    latest_dna = await db.scalar(
        select(BrandDnaVersion)
        .where(BrandDnaVersion.channel_id == channel.id)
        .order_by(BrandDnaVersion.version_number.desc())
        .limit(1)
    )
    restricted = [
        str(t).lower() for t in (latest_dna.profile.get("restricted_topics", []) if latest_dna else [])
    ]

    past_titles = list(
        (
            await db.scalars(select(ContentJob.title).where(ContentJob.channel_id == channel.id).limit(50))
        ).all()
    )

    if candidates_override is not None:
        raw_candidates = candidates_override
    else:
        knowledge_rows = (
            await db.scalars(
                select(KnowledgeItem)
                .where(
                    KnowledgeItem.workspace_id == workspace_id,
                    KnowledgeItem.verification_status.in_(["EXTRACTED", "VERIFIED"]),
                )
                .order_by(KnowledgeItem.created_at.desc())
                .limit(10)
            )
        ).all()
        raw_candidates = [
            {
                "topic": k.claim_text[:220],
                "category": "emerging_trend",
                "recommended_format": "longform_5m",
                "evidence": [{"knowledge_item_id": str(k.id), "confidence": k.confidence}],
                "components": {
                    "niche_relevance": max(0.5, k.relevance_score),
                    "audience_relevance": 0.8,
                    "timeliness": 0.85,
                    "originality_potential": 0.8,
                    "research_feasibility": k.confidence,
                    "competition_gap": 0.7,
                    "strategic_alignment": 0.8,
                },
            }
            for k in knowledge_rows
        ]
        if not raw_candidates:
            raw_candidates = [
                {
                    "topic": f"Why {channel.current_genre} is shifting faster than expected",
                    "category": "evergreen",
                    "recommended_format": "longform_5m",
                    "evidence": [{"note": f"Channel niche baseline ({channel.current_genre})"}],
                    "components": {
                        "niche_relevance": 0.9,
                        "audience_relevance": 0.8,
                        "timeliness": 0.7,
                        "originality_potential": 0.75,
                        "research_feasibility": 0.85,
                        "competition_gap": 0.65,
                        "strategic_alignment": 0.85,
                    },
                }
            ]

    created: list[ContentOpportunity] = []
    for cand in raw_candidates:
        topic = str(cand["topic"]).strip()
        if any(token_jaccard_similarity(topic, prev) >= 0.80 for prev in past_titles):
            continue

        # TREND-05: Eligibility constraints override score.
        blocked_reason = ""
        is_blocked = False
        lower_topic = topic.lower()
        for bad in restricted:
            if bad and bad in lower_topic:
                is_blocked = True
                blocked_reason = f"Matches restricted Brand DNA topic: '{bad}'."
                break
        if cand.get("rights_or_safety_violation"):
            is_blocked = True
            blocked_reason = str(cand.get("risk_notes") or "Rights or safety restriction violated.")

        components = cand.get("components", {})
        score = 0.0 if is_blocked else compute_weighted_score(components, weights)
        opp = ContentOpportunity(
            workspace_id=workspace_id,
            channel_id=channel.id,
            topic=topic,
            category=cand.get("category", "emerging_trend"),
            recommended_format=cand.get("recommended_format", "longform_5m"),
            opportunity_score=score,
            score_breakdown={
                "weights": weights or DEFAULT_OPPORTUNITY_WEIGHTS,
                "components": components,
            },
            evidence=cand.get("evidence", []),
            eligibility_blocked=is_blocked,
            risk_notes=blocked_reason or str(cand.get("risk_notes", "")),
            status="REJECTED" if is_blocked else "PROPOSED",
            rejection_reason=blocked_reason,
        )
        db.add(opp)
        created.append(opp)

    await db.commit()
    for o in created:
        await db.refresh(o)
    return sorted(created, key=lambda o: o.opportunity_score, reverse=True)


async def list_opportunities(
    db: AsyncSession, workspace_id: UUID, channel_id: UUID | None = None
) -> list[ContentOpportunity]:
    stmt = (
        select(ContentOpportunity)
        .where(ContentOpportunity.workspace_id == workspace_id)
        .order_by(ContentOpportunity.opportunity_score.desc(), ContentOpportunity.created_at.desc())
    )
    if channel_id:
        stmt = stmt.where(ContentOpportunity.channel_id == channel_id)
    return list((await db.scalars(stmt)).all())


async def review_opportunity(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    opportunity_id: UUID,
    action: str,
    reason: str = "",
    edited_topic: str | None = None,
) -> ContentOpportunity:
    opp = await db.scalar(
        select(ContentOpportunity).where(
            ContentOpportunity.id == opportunity_id,
            ContentOpportunity.workspace_id == workspace_id,
        )
    )
    if not opp:
        raise AppError("OPPORTUNITY_NOT_FOUND", "Content opportunity not found.", status_code=404)
    if action == "approve" and opp.eligibility_blocked:
        raise AppError(
            "ELIGIBILITY_BLOCKED",
            f"Cannot approve blocked opportunity: {opp.risk_notes}",
            status_code=400,
        )

    if edited_topic:
        opp.topic = edited_topic
    if action == "approve":
        opp.status = "APPROVED"
    elif action == "reject":
        opp.status = "REJECTED"
        opp.rejection_reason = reason or "Rejected by operator"
    elif action == "defer":
        opp.status = "DEFERRED"
    else:
        raise AppError("INVALID_ACTION", f"Unsupported opportunity action '{action}'.")

    await db.commit()
    await db.refresh(opp)
    return opp
