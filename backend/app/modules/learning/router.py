"""Learning records, experiments, and controlled strategy evolution API routes."""

from typing import Any, Literal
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
from app.modules.learning.models import Experiment, LearningRecord
from app.modules.learning.service import (
    apply_learning_to_strategy,
    create_experiment,
    create_learning_record,
    evaluate_experiment,
    record_experiment_result,
    review_learning_record,
)

learning_router = APIRouter(prefix="/learning", tags=["Learning"])
experiments_router = APIRouter(prefix="/experiments", tags=["Experiments"])


class LearningCreateRequest(BaseModel):
    channel_id: UUID
    learning_type: Literal["internal", "external", "combined"] = "internal"
    category: str = Field(default="hook", max_length=64)
    observation: str = Field(min_length=3)
    hypothesis: str = Field(min_length=3)
    sample_size: int = Field(default=1, ge=1)
    evidence: dict[str, Any] = Field(default_factory=dict)
    alternative_explanations: list[str] = Field(default_factory=list)
    proposed_change: dict[str, Any] | None = None
    conflicting_external_claim: str | None = None
    is_platform_policy_conflict: bool = False


class LearningReviewRequest(BaseModel):
    approved: bool


class ApplyStrategyRequest(BaseModel):
    auto_apply_low_risk: bool = True


class ExperimentCreateRequest(BaseModel):
    learning_record_id: UUID
    variable_tested: str = Field(min_length=2, max_length=80)
    primary_metric: str = Field(min_length=2, max_length=80)
    baseline_value: float
    min_improvement_pct: float = 10.0
    min_evidence_samples: int = Field(default=3, ge=2, le=50)


class ExperimentSampleRequest(BaseModel):
    content_job_id: UUID
    measured_values: dict[str, Any]
    notes: str = ""


def _learn_to_dict(r: LearningRecord) -> dict:
    return {
        "id": str(r.id),
        "channel_id": str(r.channel_id),
        "learning_type": r.learning_type,
        "category": r.category,
        "observation": r.observation,
        "hypothesis": r.hypothesis,
        "evidence_strength": r.evidence_strength,
        "sample_size": r.sample_size,
        "confidence": r.confidence,
        "risk_level": r.risk_level,
        "status": r.status,
        "proposed_change": r.proposed_change,
        "conflict_report": r.conflict_report,
        "approval_status": r.approval_status,
        "created_at": r.created_at.isoformat(),
    }


def _exp_to_dict(e: Experiment) -> dict:
    return {
        "id": str(e.id),
        "learning_record_id": str(e.learning_record_id),
        "channel_id": str(e.channel_id),
        "hypothesis": e.hypothesis,
        "variable_tested": e.variable_tested,
        "primary_metric": e.primary_metric,
        "baseline_definition": e.baseline_definition,
        "min_evidence_samples": e.min_evidence_samples,
        "risk_level": e.risk_level,
        "status": e.status,
        "outcome": e.outcome,
        "started_at": e.started_at.isoformat(),
        "completed_at": e.completed_at.isoformat() if e.completed_at else None,
    }


@learning_router.get("")
async def get_learnings(
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.VIEWER)),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.scalars(
            select(LearningRecord)
            .where(LearningRecord.workspace_id == ctx.workspace_id)
            .order_by(LearningRecord.created_at.desc())
        )
    ).all()
    return success_response([_learn_to_dict(r) for r in rows])


@learning_router.post("", status_code=status.HTTP_201_CREATED)
async def post_learning(
    payload: LearningCreateRequest,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.EDITOR)),
    db: AsyncSession = Depends(get_db),
):
    rec = await create_learning_record(
        db,
        workspace_id=ctx.workspace_id,
        channel_id=payload.channel_id,
        learning_type=payload.learning_type,
        category=payload.category,
        observation=payload.observation,
        hypothesis=payload.hypothesis,
        sample_size=payload.sample_size,
        evidence=payload.evidence,
        alternative_explanations=payload.alternative_explanations,
        proposed_change=payload.proposed_change,
        conflicting_external_claim=payload.conflicting_external_claim,
        is_platform_policy_conflict=payload.is_platform_policy_conflict,
    )
    return success_response(_learn_to_dict(rec))


@learning_router.get("/{learning_id}")
async def get_learning_detail(
    learning_id: UUID,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.VIEWER)),
    db: AsyncSession = Depends(get_db),
):
    rec = await db.scalar(
        select(LearningRecord).where(
            LearningRecord.id == learning_id,
            LearningRecord.workspace_id == ctx.workspace_id,
        )
    )
    if not rec:
        raise AppError("LEARNING_NOT_FOUND", "Learning record not found.", status_code=404)
    return success_response(_learn_to_dict(rec))


@learning_router.post("/{learning_id}/review")
async def post_review_learning(
    learning_id: UUID,
    payload: LearningReviewRequest,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    rec = await review_learning_record(
        db,
        workspace_id=ctx.workspace_id,
        learning_id=learning_id,
        approved=payload.approved,
        reviewer_id=ctx.user.id,
    )
    return success_response(_learn_to_dict(rec))


@learning_router.post("/{learning_id}/apply-strategy")
async def post_apply_strategy(
    learning_id: UUID,
    payload: ApplyStrategyRequest | None = None,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    req = payload or ApplyStrategyRequest()
    result = await apply_learning_to_strategy(
        db,
        workspace_id=ctx.workspace_id,
        learning_id=learning_id,
        auto_apply_low_risk=req.auto_apply_low_risk,
        actor_id=str(ctx.user.id),
    )
    return success_response(result)


@experiments_router.get("")
async def get_experiments(
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.VIEWER)),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.scalars(
            select(Experiment)
            .where(Experiment.workspace_id == ctx.workspace_id)
            .order_by(Experiment.started_at.desc())
        )
    ).all()
    return success_response([_exp_to_dict(e) for e in rows])


@experiments_router.post("", status_code=status.HTTP_201_CREATED)
async def post_create_experiment(
    payload: ExperimentCreateRequest,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.EDITOR)),
    db: AsyncSession = Depends(get_db),
):
    exp = await create_experiment(
        db,
        workspace_id=ctx.workspace_id,
        learning_record_id=payload.learning_record_id,
        variable_tested=payload.variable_tested,
        primary_metric=payload.primary_metric,
        baseline_value=payload.baseline_value,
        min_improvement_pct=payload.min_improvement_pct,
        min_evidence_samples=payload.min_evidence_samples,
    )
    return success_response(_exp_to_dict(exp))


@experiments_router.post("/{experiment_id}/results", status_code=status.HTTP_201_CREATED)
async def post_experiment_result(
    experiment_id: UUID,
    payload: ExperimentSampleRequest,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.EDITOR)),
    db: AsyncSession = Depends(get_db),
):
    res = await record_experiment_result(
        db,
        workspace_id=ctx.workspace_id,
        experiment_id=experiment_id,
        content_job_id=payload.content_job_id,
        measured_values=payload.measured_values,
        notes=payload.notes,
    )
    return success_response(
        {
            "id": str(res.id),
            "experiment_id": str(res.experiment_id),
            "evaluation": res.evaluation,
            "measured_values": res.measured_values,
        }
    )


@experiments_router.post("/{experiment_id}/evaluate")
async def post_evaluate_experiment(
    experiment_id: UUID,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.EDITOR)),
    db: AsyncSession = Depends(get_db),
):
    exp = await evaluate_experiment(db, workspace_id=ctx.workspace_id, experiment_id=experiment_id)
    return success_response(_exp_to_dict(exp))
