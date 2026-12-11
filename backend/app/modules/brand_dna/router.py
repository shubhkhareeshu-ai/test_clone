"""Brand DNA & dynamic genre switch API routes."""

from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import WorkspaceContext, require_role
from app.core.database import get_db
from app.core.permissions import WorkspaceRole
from app.core.responses import success_response
from app.modules.brand_dna.schemas import CreateBrandDnaVersionRequest, GenreSwitchRequest
from app.modules.brand_dna.service import (
    create_brand_dna_version,
    get_latest_brand_dna,
    list_brand_dna_versions,
    switch_channel_genre,
)

router = APIRouter(prefix="/channels/{channel_id}", tags=["Brand DNA"])


@router.get("/brand-dna")
async def get_active_brand_dna(
    channel_id: UUID,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.VIEWER)),
    db: AsyncSession = Depends(get_db),
):
    dna = await get_latest_brand_dna(db, ctx.workspace_id, channel_id)
    return success_response(dna.model_dump(mode="json"))


@router.get("/brand-dna/versions")
async def get_brand_dna_history(
    channel_id: UUID,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.VIEWER)),
    db: AsyncSession = Depends(get_db),
):
    versions = await list_brand_dna_versions(db, ctx.workspace_id, channel_id)
    return success_response([v.model_dump(mode="json") for v in versions])


@router.post("/brand-dna/versions", status_code=status.HTTP_201_CREATED)
async def post_brand_dna_version(
    channel_id: UUID,
    payload: CreateBrandDnaVersionRequest,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.EDITOR)),
    db: AsyncSession = Depends(get_db),
):
    dna = await create_brand_dna_version(db, ctx.workspace_id, channel_id, ctx.user.id, payload)
    return success_response(dna.model_dump(mode="json"))


@router.post("/genre-switch", status_code=status.HTTP_201_CREATED)
async def post_genre_switch(
    channel_id: UUID,
    payload: GenreSwitchRequest,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.EDITOR)),
    db: AsyncSession = Depends(get_db),
):
    dna = await switch_channel_genre(db, ctx.workspace_id, channel_id, ctx.user.id, payload)
    return success_response(dna.model_dump(mode="json"))
