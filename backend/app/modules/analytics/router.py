"""Analytics, comparison groups, and diagnosis API routes."""

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import WorkspaceContext, require_role
from app.core.database import get_db
from app.core.permissions import WorkspaceRole
from app.core.responses import success_response
from app.modules.analytics.models import DiagnosisReport
from app.modules.analytics.service import (
    compute_comparison_group,
    diagnose_content_performance,
    get_analytics_overview,
    get_job_metrics_map,
    sync_publishing_analytics,
)

router = APIRouter(prefix="/analytics", tags=["Analytics"])


class SyncAnalyticsRequest(BaseModel):
    measurement_period: str = "24h"
    metrics_override: dict[str, Any] | None = None


class DiagnoseRequest(BaseModel):
    platform: str = "youtube"
    measurement_period: str = "24h"


def _diag_to_dict(d: DiagnosisReport) -> dict:
    return {
        "id": str(d.id),
        "channel_id": str(d.channel_id),
        "content_job_id": str(d.content_job_id),
        "problem": d.problem,
        "relevant_metrics": d.relevant_metrics,
        "comparison_group_summary": d.comparison_group_summary,
        "comparability_level": d.comparability_level,
        "supporting_evidence": d.supporting_evidence,
        "possible_explanations": d.possible_explanations,
        "alternative_explanations": d.alternative_explanations,
        "confidence": d.confidence,
        "recommended_next_action": d.recommended_next_action,
        "experiment_required": d.experiment_required,
        "created_at": d.created_at.isoformat(),
    }


@router.get("/overview")
async def overview(
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.VIEWER)),
    db: AsyncSession = Depends(get_db),
):
    data = await get_analytics_overview(db, ctx.workspace_id)
    return success_response(data)


@router.post("/publishing/{publishing_id}/sync", status_code=status.HTTP_201_CREATED)
async def sync_snapshots(
    publishing_id: UUID,
    payload: SyncAnalyticsRequest | None = None,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.EDITOR)),
    db: AsyncSession = Depends(get_db),
):
    req = payload or SyncAnalyticsRequest()
    snaps = await sync_publishing_analytics(
        db,
        workspace_id=ctx.workspace_id,
        publishing_id=publishing_id,
        measurement_period=req.measurement_period,
        metrics_override=req.metrics_override,
    )
    return success_response(
        {
            "snapshots_recorded": len(snaps),
            "measurement_period": req.measurement_period,
        }
    )


@router.get("/content/{content_id}")
async def get_content_analytics(
    content_id: UUID,
    platform: str = Query(default="youtube"),
    measurement_period: str = Query(default="24h"),
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.VIEWER)),
    db: AsyncSession = Depends(get_db),
):
    metrics = await get_job_metrics_map(
        db,
        workspace_id=ctx.workspace_id,
        content_job_id=content_id,
        platform=platform,
        measurement_period=measurement_period,
    )
    return success_response(
        {
            "content_job_id": str(content_id),
            "platform": platform,
            "measurement_period": measurement_period,
            "metrics": metrics,
        }
    )


@router.get("/comparisons")
async def get_comparisons(
    content_id: UUID = Query(...),
    platform: str = Query(default="youtube"),
    measurement_period: str = Query(default="24h"),
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.VIEWER)),
    db: AsyncSession = Depends(get_db),
):
    comp = await compute_comparison_group(
        db,
        workspace_id=ctx.workspace_id,
        content_job_id=content_id,
        platform=platform,
        measurement_period=measurement_period,
    )
    return success_response(comp)


@router.post("/content/{content_id}/diagnose", status_code=status.HTTP_201_CREATED)
async def post_diagnose(
    content_id: UUID,
    payload: DiagnoseRequest | None = None,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.EDITOR)),
    db: AsyncSession = Depends(get_db),
):
    req = payload or DiagnoseRequest()
    report = await diagnose_content_performance(
        db,
        workspace_id=ctx.workspace_id,
        content_job_id=content_id,
        platform=req.platform,
        measurement_period=req.measurement_period,
    )
    return success_response(_diag_to_dict(report))


@router.get("/diagnoses")
async def get_diagnoses(
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.VIEWER)),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.scalars(
            select(DiagnosisReport)
            .where(DiagnosisReport.workspace_id == ctx.workspace_id)
            .order_by(DiagnosisReport.created_at.desc())
            .limit(30)
        )
    ).all()
    return success_response([_diag_to_dict(d) for d in rows])
