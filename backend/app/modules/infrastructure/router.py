"""Infrastructure & Docker connection API routes."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import WorkspaceContext, require_role
from app.core.database import get_db
from app.core.permissions import WorkspaceRole
from app.core.responses import success_response
from app.modules.infrastructure.service import (
    DEFAULT_DOCKER_MINIO_URL,
    DEFAULT_DOCKER_POSTGRES_URL,
    DEFAULT_DOCKER_REDIS_URL,
    connect_docker_services,
    get_infrastructure_status,
    switch_to_local_mode,
)

router = APIRouter(prefix="/infrastructure", tags=["Infrastructure"])


class DockerConnectRequest(BaseModel):
    postgres_url: str = DEFAULT_DOCKER_POSTGRES_URL
    redis_url: str = DEFAULT_DOCKER_REDIS_URL
    storage_endpoint_url: str = DEFAULT_DOCKER_MINIO_URL


class LocalModeRequest(BaseModel):
    stop_containers: bool = False


@router.get("/status")
async def get_infra_status(
    _: WorkspaceContext = Depends(require_role(WorkspaceRole.VIEWER)),
):
    report = await get_infrastructure_status()
    return success_response(report)


@router.post("/docker/connect")
async def post_docker_connect(
    payload: DockerConnectRequest | None = None,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    req = payload or DockerConnectRequest()
    result = await connect_docker_services(
        db,
        user_id=ctx.user.id,
        workspace_id=ctx.workspace_id,
        postgres_url=req.postgres_url,
        redis_url=req.redis_url,
        storage_endpoint_url=req.storage_endpoint_url,
    )
    return success_response(result)


@router.post("/docker/local-mode")
async def post_local_mode(
    payload: LocalModeRequest | None = None,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    req = payload or LocalModeRequest()
    result = await switch_to_local_mode(
        db,
        user_id=ctx.user.id,
        workspace_id=ctx.workspace_id,
        stop_containers=req.stop_containers,
    )
    return success_response(result)
