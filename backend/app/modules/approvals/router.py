"""Approvals queue API routes."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import WorkspaceContext, require_role
from app.core.database import get_db
from app.core.permissions import WorkspaceRole
from app.core.responses import success_response
from app.modules.approvals.models import Approval
from app.modules.approvals.service import list_approvals, resolve_approval

router = APIRouter(prefix="/approvals", tags=["Approvals"])


class ApprovalDecisionRequest(BaseModel):
    feedback_notes: str = Field(default="", max_length=500)


def _app_to_dict(a: Approval) -> dict:
    return {
        "id": str(a.id),
        "content_job_id": str(a.content_job_id),
        "content_version_ref": a.content_version_ref,
        "approval_stage": a.approval_stage,
        "decision": a.decision,
        "feedback_notes": a.feedback_notes,
        "decided_at": a.decided_at.isoformat() if a.decided_at else None,
        "created_at": a.created_at.isoformat(),
    }


@router.get("")
async def get_approvals(
    decision: str | None = Query(default=None),
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.VIEWER)),
    db: AsyncSession = Depends(get_db),
):
    rows = await list_approvals(db, ctx.workspace_id, decision_filter=decision)
    return success_response([_app_to_dict(a) for a in rows])


@router.post("/{approval_id}/approve")
async def post_approve(
    approval_id: UUID,
    payload: ApprovalDecisionRequest | None = None,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.REVIEWER)),
    db: AsyncSession = Depends(get_db),
):
    req = payload or ApprovalDecisionRequest()
    app = await resolve_approval(
        db,
        workspace_id=ctx.workspace_id,
        approval_id=approval_id,
        approved=True,
        reviewer_id=ctx.user.id,
        feedback_notes=req.feedback_notes,
    )
    return success_response(_app_to_dict(app))


@router.post("/{approval_id}/reject")
async def post_reject(
    approval_id: UUID,
    payload: ApprovalDecisionRequest | None = None,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.REVIEWER)),
    db: AsyncSession = Depends(get_db),
):
    req = payload or ApprovalDecisionRequest()
    app = await resolve_approval(
        db,
        workspace_id=ctx.workspace_id,
        approval_id=approval_id,
        approved=False,
        reviewer_id=ctx.user.id,
        feedback_notes=req.feedback_notes,
    )
    return success_response(_app_to_dict(app))
