"""Role-Based Access Control (RBAC) definitions and permission helpers."""

from enum import StrEnum

from fastapi import status

from app.core.exceptions import AppError


class WorkspaceRole(StrEnum):
    OWNER = "OWNER"
    ADMIN = "ADMIN"
    EDITOR = "EDITOR"
    REVIEWER = "REVIEWER"
    VIEWER = "VIEWER"


ROLE_RANK: dict[WorkspaceRole, int] = {
    WorkspaceRole.VIEWER: 1,
    WorkspaceRole.REVIEWER: 2,
    WorkspaceRole.EDITOR: 3,
    WorkspaceRole.ADMIN: 4,
    WorkspaceRole.OWNER: 5,
}


def ensure_min_role(user_role: WorkspaceRole, minimum_role: WorkspaceRole) -> None:
    """Raise 403 AppError if user_role does not satisfy minimum_role."""
    if ROLE_RANK[user_role] < ROLE_RANK[minimum_role]:
        raise AppError(
            "FORBIDDEN",
            f"Requires at least {minimum_role.value} role for this operation.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
