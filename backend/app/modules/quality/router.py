"""QA Gatekeeper API routes."""

from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import WorkspaceContext, require_role
from app.core.database import get_db
from app.core.exceptions import AppError
from app.core.permissions import WorkspaceRole
from app.core.responses import success_response
from app.modules.content.models import ContentJob
from app.modules.quality.models import QaReport
from app.modules.quality.service import run_qa_gatekeeper

router = APIRouter(prefix="/content/{content_id}/qa", tags=["Quality Assurance"])


def _qa_to_dict(r: QaReport) -> dict:
    return {
        "id": str(r.id),
        "content_job_id": str(r.content_job_id),
        "content_version_ref": r.content_version_ref,
        "overall_status": r.overall_status,
        "checks": r.checks,
        "blocking_failures": r.blocking_failures,
        "created_at": r.created_at.isoformat(),
    }


@router.post("", status_code=status.HTTP_201_CREATED)
async def post_run_qa(
    content_id: UUID,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.EDITOR)),
    db: AsyncSession = Depends(get_db),
):
    report = await run_qa_gatekeeper(db, workspace_id=ctx.workspace_id, content_job_id=content_id)
    return success_response(_qa_to_dict(report))


@router.get("")
async def get_qa_reports(
    content_id: UUID,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.VIEWER)),
    db: AsyncSession = Depends(get_db),
):
    job = await db.scalar(
        select(ContentJob).where(ContentJob.id == content_id, ContentJob.workspace_id == ctx.workspace_id)
    )
    if not job:
        raise AppError("CONTENT_JOB_NOT_FOUND", "Content job not found.", status_code=404)
    reports = (
        await db.scalars(
            select(QaReport).where(QaReport.content_job_id == content_id).order_by(QaReport.created_at.desc())
        )
    ).all()
    return success_response([_qa_to_dict(r) for r in reports])
