"""FastAPI dependencies for authentication and workspace RBAC."""

from dataclasses import dataclass
from uuid import UUID

from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import AppError
from app.core.permissions import WorkspaceRole, ensure_min_role
from app.core.security import decode_access_token
from app.modules.users.models import User, WorkspaceMember

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass
class WorkspaceContext:
    user: User
    workspace_id: UUID
    role: WorkspaceRole


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    if not credentials:
        raise AppError("UNAUTHORIZED", "Authentication credentials required.", status_code=401)
    payload = decode_access_token(credentials.credentials)
    user_id = UUID(payload["sub"])
    user = await db.scalar(select(User).where(User.id == user_id))
    if not user or user.status != "ACTIVE":
        raise AppError("UNAUTHORIZED", "User not found or inactive.", status_code=401)
    return user


async def get_workspace_context(
    x_workspace_id: str | None = Header(default=None, alias="X-Workspace-ID"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WorkspaceContext:
    """Resolve active workspace from X-Workspace-ID header (or user's primary workspace)."""
    if x_workspace_id:
        try:
            ws_id = UUID(x_workspace_id)
        except ValueError as exc:
            raise AppError("INVALID_WORKSPACE_ID", "Invalid X-Workspace-ID header.", status_code=400) from exc
        membership = await db.scalar(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == ws_id,
                WorkspaceMember.user_id == user.id,
            )
        )
    else:
        membership = await db.scalar(
            select(WorkspaceMember)
            .where(WorkspaceMember.user_id == user.id)
            .order_by(WorkspaceMember.created_at.asc())
        )

    if not membership:
        raise AppError("WORKSPACE_ACCESS_DENIED", "No access to requested workspace.", status_code=403)

    return WorkspaceContext(
        user=user,
        workspace_id=membership.workspace_id,
        role=WorkspaceRole(membership.role),
    )


def require_role(minimum_role: WorkspaceRole):
    """Dependency factory enforcing minimum workspace RBAC role."""

    async def _checker(ctx: WorkspaceContext = Depends(get_workspace_context)) -> WorkspaceContext:
        ensure_min_role(ctx.role, minimum_role)
        return ctx

    return _checker
