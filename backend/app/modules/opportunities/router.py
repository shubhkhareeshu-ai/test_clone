"""Opportunities API routes."""

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import WorkspaceContext, require_role
from app.core.database import get_db
from app.core.permissions import WorkspaceRole
from app.core.responses import success_response
from app.modules.opportunities.models import ContentOpportunity
from app.modules.opportunities.service import (
    discover_opportunities,
    list_opportunities,
    review_opportunity,
)

router = APIRouter(prefix="/opportunities", tags=["Opportunities"])


class DiscoverRequest(BaseModel):
    channel_id: UUID
    weights: dict[str, float] | None = None
    candidates: list[dict[str, Any]] | None = None


class OpportunityReviewRequest(BaseModel):
    reason: str = Field(default="", max_length=500)
    edited_topic: str | None = Field(default=None, max_length=300)


def _opp_to_dict(o: ContentOpportunity) -> dict:
    return {
        "id": str(o.id),
        "channel_id": str(o.channel_id),
        "topic": o.topic,
        "category": o.category,
        "recommended_format": o.recommended_format,
        "opportunity_score": o.opportunity_score,
        "score_breakdown": o.score_breakdown,
        "evidence": o.evidence,
        "eligibility_blocked": o.eligibility_blocked,
        "risk_notes": o.risk_notes,
        "status": o.status,
        "rejection_reason": o.rejection_reason,
        "created_at": o.created_at.isoformat(),
    }


@router.get("")
async def get_opportunities(
    channel_id: UUID | None = Query(default=None),
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.VIEWER)),
    db: AsyncSession = Depends(get_db),
):
    rows = await list_opportunities(db, ctx.workspace_id, channel_id=channel_id)
    return success_response([_opp_to_dict(o) for o in rows])


@router.post("/discover", status_code=status.HTTP_201_CREATED)
async def post_discover(
    payload: DiscoverRequest,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.EDITOR)),
    db: AsyncSession = Depends(get_db),
):
    rows = await discover_opportunities(
        db,
        workspace_id=ctx.workspace_id,
        channel_id=payload.channel_id,
        weights=payload.weights,
        candidates_override=payload.candidates,
    )
    return success_response([_opp_to_dict(o) for o in rows])


@router.post("/{opportunity_id}/approve")
async def post_approve(
    opportunity_id: UUID,
    payload: OpportunityReviewRequest | None = None,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.REVIEWER)),
    db: AsyncSession = Depends(get_db),
):
    req = payload or OpportunityReviewRequest()
    opp = await review_opportunity(
        db,
        workspace_id=ctx.workspace_id,
        opportunity_id=opportunity_id,
        action="approve",
        edited_topic=req.edited_topic,
    )
    return success_response(_opp_to_dict(opp))


@router.post("/{opportunity_id}/reject")
async def post_reject(
    opportunity_id: UUID,
    payload: OpportunityReviewRequest | None = None,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.REVIEWER)),
    db: AsyncSession = Depends(get_db),
):
    req = payload or OpportunityReviewRequest()
    opp = await review_opportunity(
        db,
        workspace_id=ctx.workspace_id,
        opportunity_id=opportunity_id,
        action="reject",
        reason=req.reason,
    )
    return success_response(_opp_to_dict(opp))


@router.post("/{opportunity_id}/defer")
async def post_defer(
    opportunity_id: UUID,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.REVIEWER)),
    db: AsyncSession = Depends(get_db),
):
    opp = await review_opportunity(
        db,
        workspace_id=ctx.workspace_id,
        opportunity_id=opportunity_id,
        action="defer",
    )
    return success_response(_opp_to_dict(opp))
