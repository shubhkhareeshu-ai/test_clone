"""Auth and workspace API routes."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_user
from app.core.database import get_db
from app.core.responses import success_response
from app.modules.users.models import User
from app.modules.users.schemas import (
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    RegisterRequest,
    UserOut,
    WorkspaceCreateRequest,
)
from app.modules.users.service import (
    create_workspace,
    list_user_workspaces,
    login_user,
    register_user,
    revoke_refresh_token,
    rotate_refresh_token,
)

auth_router = APIRouter(prefix="/auth", tags=["Authentication"])
workspace_router = APIRouter(prefix="/workspaces", tags=["Workspaces"])


@auth_router.post("/register", status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest, db: AsyncSession = Depends(get_db)):
    result = await register_user(db, payload)
    return success_response(result.model_dump(mode="json"))


@auth_router.post("/login")
async def login(payload: LoginRequest, db: AsyncSession = Depends(get_db)):
    result = await login_user(db, payload)
    return success_response(result.model_dump(mode="json"))


@auth_router.post("/refresh")
async def refresh(payload: RefreshRequest, db: AsyncSession = Depends(get_db)):
    result = await rotate_refresh_token(db, payload.refresh_token)
    return success_response(result.model_dump(mode="json"))


@auth_router.post("/logout")
async def logout(payload: LogoutRequest, db: AsyncSession = Depends(get_db)):
    await revoke_refresh_token(db, payload.refresh_token)
    return success_response({"logged_out": True})


@auth_router.get("/me")
async def me(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    workspaces = await list_user_workspaces(db, user.id)
    return success_response(
        {
            "user": UserOut(
                id=user.id,
                email=user.email,
                full_name=user.full_name,
                status=user.status,
                created_at=user.created_at,
            ).model_dump(mode="json"),
            "workspaces": [w.model_dump(mode="json") for w in workspaces],
        }
    )


@workspace_router.get("")
async def get_workspaces(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    workspaces = await list_user_workspaces(db, user.id)
    return success_response([w.model_dump(mode="json") for w in workspaces])


@workspace_router.post("", status_code=status.HTTP_201_CREATED)
async def post_workspace(
    payload: WorkspaceCreateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    workspace = await create_workspace(db, user, payload.name)
    return success_response(workspace.model_dump(mode="json"))
