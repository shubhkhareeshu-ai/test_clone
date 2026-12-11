"""Auth, user, and workspace business logic."""

from datetime import UTC, datetime
from uuid import UUID

from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.exceptions import AppError
from app.core.permissions import WorkspaceRole
from app.core.security import (
    create_access_token,
    create_refresh_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.modules.users.audit_models import AuditLog
from app.modules.users.models import RefreshToken, User, Workspace, WorkspaceMember
from app.modules.users.schemas import (
    AuthTokensOut,
    LoginRequest,
    RegisterRequest,
    UserOut,
    WorkspaceOut,
)


def _to_user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        status=user.status,
        created_at=user.created_at,
    )


async def list_user_workspaces(db: AsyncSession, user_id: UUID) -> list[WorkspaceOut]:
    stmt = (
        select(Workspace, WorkspaceMember.role)
        .join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.id)
        .where(WorkspaceMember.user_id == user_id)
        .order_by(Workspace.created_at.asc())
    )
    rows = (await db.execute(stmt)).all()
    return [
        WorkspaceOut(
            id=ws.id,
            name=ws.name,
            role=role,
            status=ws.status,
            created_at=ws.created_at,
        )
        for ws, role in rows
    ]


async def _issue_tokens(db: AsyncSession, user: User) -> AuthTokensOut:
    settings = get_settings()
    access_token = create_access_token(str(user.id), {"email": user.email})
    raw_refresh, refresh_hash, expires_at = create_refresh_token(str(user.id))

    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=refresh_hash,
            expires_at=expires_at,
        )
    )
    await db.commit()
    workspaces = await list_user_workspaces(db, user.id)
    return AuthTokensOut(
        access_token=access_token,
        refresh_token=raw_refresh,
        expires_in_seconds=settings.access_token_expire_minutes * 60,
        user=_to_user_out(user),
        workspaces=workspaces,
    )


async def register_user(db: AsyncSession, payload: RegisterRequest) -> AuthTokensOut:
    existing = await db.scalar(select(User).where(User.email == payload.email.lower()))
    if existing:
        raise AppError("EMAIL_EXISTS", "An account with this email already exists.", status_code=409)

    user = User(
        email=payload.email.lower(),
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    await db.flush()

    workspace = Workspace(owner_user_id=user.id, name=payload.workspace_name)
    db.add(workspace)
    await db.flush()

    db.add(
        WorkspaceMember(
            workspace_id=workspace.id,
            user_id=user.id,
            role=WorkspaceRole.OWNER.value,
        )
    )
    db.add(
        AuditLog(
            actor_type="user",
            actor_id=str(user.id),
            action="user.registered",
            resource_type="workspace",
            resource_id=str(workspace.id),
            details={"email": user.email},
        )
    )
    return await _issue_tokens(db, user)


async def login_user(db: AsyncSession, payload: LoginRequest) -> AuthTokensOut:
    user = await db.scalar(select(User).where(User.email == payload.email.lower()))
    if not user or not verify_password(payload.password, user.password_hash):
        raise AppError(
            "INVALID_CREDENTIALS",
            "Invalid email or password.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    if user.status != "ACTIVE":
        raise AppError("ACCOUNT_INACTIVE", "User account is not active.", status_code=403)
    return await _issue_tokens(db, user)


async def rotate_refresh_token(db: AsyncSession, raw_refresh_token: str) -> AuthTokensOut:
    token_digest = hash_token(raw_refresh_token)
    stored = await db.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_digest))
    now = datetime.now(UTC)

    if not stored or stored.revoked_at is not None:
        raise AppError("INVALID_REFRESH_TOKEN", "Refresh token is invalid or revoked.", status_code=401)
    expires_at = stored.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    if expires_at <= now:
        raise AppError("REFRESH_TOKEN_EXPIRED", "Refresh token has expired.", status_code=401)

    stored.revoked_at = now
    user = await db.scalar(select(User).where(User.id == stored.user_id))
    if not user:
        raise AppError("USER_NOT_FOUND", "Associated user does not exist.", status_code=401)
    return await _issue_tokens(db, user)


async def revoke_refresh_token(db: AsyncSession, raw_refresh_token: str) -> None:
    token_digest = hash_token(raw_refresh_token)
    stored = await db.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_digest))
    if stored and stored.revoked_at is None:
        stored.revoked_at = datetime.now(UTC)
        await db.commit()


async def create_workspace(db: AsyncSession, user: User, name: str) -> WorkspaceOut:
    workspace = Workspace(owner_user_id=user.id, name=name)
    db.add(workspace)
    await db.flush()
    db.add(
        WorkspaceMember(
            workspace_id=workspace.id,
            user_id=user.id,
            role=WorkspaceRole.OWNER.value,
        )
    )
    await db.commit()
    await db.refresh(workspace)
    return WorkspaceOut(
        id=workspace.id,
        name=workspace.name,
        role=WorkspaceRole.OWNER.value,
        status=workspace.status,
        created_at=workspace.created_at,
    )
