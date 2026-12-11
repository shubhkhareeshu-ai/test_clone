"""Version-specific human approval management and automatic invalidation."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.modules.approvals.models import Approval
from app.modules.content.models import ContentJob
from app.modules.users.audit_models import AuditLog


async def invalidate_approvals_for_job(
    db: AsyncSession,
    content_job_id: UUID,
    *,
    reason: str,
) -> int:
    """QA-07: Material modification invalidates prior approvals and forces revalidation."""
    rows = (
        await db.scalars(
            select(Approval).where(
                Approval.content_job_id == content_job_id,
                Approval.decision.in_(["APPROVED", "PENDING"]),
            )
        )
    ).all()
    count = 0
    for app in rows:
        app.decision = "INVALIDATED"
        app.feedback_notes = f"Invalidated: {reason}"
        count += 1
    if count:
        db.add(
            AuditLog(
                actor_type="system",
                actor_id="qa_governance",
                action="approval.invalidated",
                resource_type="content_job",
                resource_id=str(content_job_id),
                details={"reason": reason, "invalidated_count": count},
            )
        )
    return count


async def list_approvals(
    db: AsyncSession, workspace_id: UUID, decision_filter: str | None = None
) -> list[Approval]:
    stmt = select(Approval).where(Approval.workspace_id == workspace_id).order_by(Approval.created_at.desc())
    if decision_filter:
        stmt = stmt.where(Approval.decision == decision_filter)
    return list((await db.scalars(stmt)).all())


async def resolve_approval(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    approval_id: UUID,
    approved: bool,
    reviewer_id: UUID,
    feedback_notes: str = "",
) -> Approval:
    approval = await db.scalar(
        select(Approval).where(
            Approval.id == approval_id,
            Approval.workspace_id == workspace_id,
        )
    )
    if not approval:
        raise AppError("APPROVAL_NOT_FOUND", "Approval record not found.", status_code=404)
    if approval.decision != "PENDING":
        raise AppError(
            "APPROVAL_NOT_PENDING",
            f"Approval is already '{approval.decision}' and cannot be re-decided.",
            status_code=409,
        )

    now = datetime.now(UTC)
    approval.decision = "APPROVED" if approved else "REJECTED"
    approval.reviewer_user_id = reviewer_id
    approval.feedback_notes = feedback_notes
    approval.decided_at = now

    job = await db.scalar(select(ContentJob).where(ContentJob.id == approval.content_job_id))
    if job:
        job.status = "APPROVED" if approved else "QA_PENDING"

    db.add(
        AuditLog(
            actor_type="user",
            actor_id=str(reviewer_id),
            action=f"approval.{approval.decision.lower()}",
            resource_type="content_job",
            resource_id=str(approval.content_job_id),
            details={"version_ref": approval.content_version_ref, "notes": feedback_notes},
        )
    )
    await db.commit()
    await db.refresh(approval)
    return approval
