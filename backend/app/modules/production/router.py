"""Production, scenes, EDL, renders, and packaging API routes."""

import hashlib
import hmac
import time
from uuid import UUID

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import AgentExecutionContext, persist_media_asset
from app.agents.production.supervisor import (
    regenerate_single_scene,
    run_full_production,
    swap_scene_asset,
)
from app.api.dependencies import WorkspaceContext, require_role
from app.config import get_settings
from app.core.database import get_db
from app.core.exceptions import AppError
from app.core.permissions import WorkspaceRole
from app.core.responses import success_response
from app.integrations.storage.providers import get_storage_provider
from app.modules.approvals.service import invalidate_approvals_for_job
from app.modules.content.models import ContentJob
from app.modules.production.models import (
    MediaAsset,
    PublishingPackage,
    RenderJob,
    Scene,
    TimelineEdlVersion,
)
from app.modules.providers.gateway import check_system_readiness
from app.modules.quality.service import run_qa_gatekeeper

router = APIRouter(tags=["Production"])


class ProduceRequest(BaseModel):
    repurpose_shorts: bool = True
    max_ai_video_ratio: float = Field(default=0.25, ge=0.0, le=1.0)
    run_qa: bool = True
    strict_readiness: bool = False


class RegenerateSceneRequest(BaseModel):
    new_prompt: str | None = Field(default=None, max_length=1000)


class SwapAssetRequest(BaseModel):
    asset_id: UUID


class UpdatePackageRequest(BaseModel):
    seo_title: str | None = Field(default=None, max_length=300)
    post_caption: str | None = None
    tags: list[str] | None = None
    hashtags: list[str] | None = None


async def _ensure_ws_job(db: AsyncSession, workspace_id: UUID, content_id: UUID) -> ContentJob:
    job = await db.scalar(
        select(ContentJob).where(ContentJob.id == content_id, ContentJob.workspace_id == workspace_id)
    )
    if not job:
        raise AppError("CONTENT_JOB_NOT_FOUND", "Content job not found.", status_code=404)
    return job


@router.post("/content/{content_id}/produce", status_code=status.HTTP_201_CREATED)
async def post_produce(
    content_id: UUID,
    payload: ProduceRequest | None = None,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.EDITOR)),
    db: AsyncSession = Depends(get_db),
):
    req = payload or ProduceRequest()
    job = await _ensure_ws_job(db, ctx.workspace_id, content_id)
    readiness = await check_system_readiness(
        db,
        workspace_id=ctx.workspace_id,
        channel_id=job.channel_id,
        strict=req.strict_readiness,
    )
    summary = await run_full_production(
        db,
        workspace_id=ctx.workspace_id,
        content_job_id=content_id,
        repurpose_shorts=req.repurpose_shorts,
        max_ai_video_ratio=req.max_ai_video_ratio,
    )
    summary["readiness_alerts"] = readiness["alerts"]
    if req.run_qa:
        qa = await run_qa_gatekeeper(db, workspace_id=ctx.workspace_id, content_job_id=content_id)
        summary["qa"] = {
            "id": str(qa.id),
            "overall_status": qa.overall_status,
            "content_version_ref": qa.content_version_ref,
            "blocking_failures": qa.blocking_failures,
        }
        derived_ids = (summary.get("derived_shorts") or {}).get("derived_short_job_ids", [])
        for child_id in derived_ids:
            await run_qa_gatekeeper(db, workspace_id=ctx.workspace_id, content_job_id=UUID(child_id))
    return success_response(summary)


@router.get("/content/{content_id}/scenes")
async def get_scenes(
    content_id: UUID,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.VIEWER)),
    db: AsyncSession = Depends(get_db),
):
    await _ensure_ws_job(db, ctx.workspace_id, content_id)
    scenes = (
        await db.scalars(
            select(Scene).where(Scene.content_job_id == content_id).order_by(Scene.scene_number.asc())
        )
    ).all()
    return success_response(
        [
            {
                "id": str(s.id),
                "scene_number": s.scene_number,
                "narration_text": s.narration_text,
                "estimated_duration_sec": s.estimated_duration_sec,
                "media_type": s.media_type,
                "generation_prompt": s.generation_prompt,
                "transition": s.transition,
                "selected_asset_id": str(s.selected_asset_id) if s.selected_asset_id else None,
                "status": s.status,
            }
            for s in scenes
        ]
    )


@router.post("/scenes/{scene_id}/regenerate")
async def post_regenerate_scene(
    scene_id: UUID,
    payload: RegenerateSceneRequest | None = None,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.EDITOR)),
    db: AsyncSession = Depends(get_db),
):
    req = payload or RegenerateSceneRequest()
    scene = await regenerate_single_scene(
        db,
        workspace_id=ctx.workspace_id,
        scene_id=scene_id,
        new_prompt=req.new_prompt,
    )
    return success_response(
        {
            "id": str(scene.id),
            "scene_number": scene.scene_number,
            "selected_asset_id": str(scene.selected_asset_id) if scene.selected_asset_id else None,
            "status": scene.status,
        }
    )


@router.patch("/scenes/{scene_id}/asset")
async def patch_swap_scene_asset(
    scene_id: UUID,
    payload: SwapAssetRequest,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.EDITOR)),
    db: AsyncSession = Depends(get_db),
):
    scene = await swap_scene_asset(
        db,
        workspace_id=ctx.workspace_id,
        scene_id=scene_id,
        asset_id=payload.asset_id,
    )
    return success_response(
        {
            "id": str(scene.id),
            "selected_asset_id": str(scene.selected_asset_id),
            "status": scene.status,
        }
    )


@router.post("/scenes/{scene_id}/upload", status_code=status.HTTP_201_CREATED)
async def post_upload_scene_clip(
    scene_id: UUID,
    file: UploadFile = File(...),
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.EDITOR)),
    db: AsyncSession = Depends(get_db),
):
    """Upload a manually created clip (e.g. from Google Flow) directly to a scene."""
    scene = await db.scalar(select(Scene).where(Scene.id == scene_id))
    if not scene:
        raise AppError("SCENE_NOT_FOUND", "Scene not found.", status_code=404)
    job = await _ensure_ws_job(db, ctx.workspace_id, scene.content_job_id)

    raw_bytes = await file.read()
    if not raw_bytes:
        raise AppError("EMPTY_UPLOAD", "Uploaded file is empty.", status_code=400)
    mime = file.content_type or "video/mp4"
    asset_type = "image" if mime.startswith("image/") else "ai_video_clip"
    filename = file.filename or f"manual_scene_{scene.scene_number}.mp4"

    exec_ctx = AgentExecutionContext(
        workspace_id=ctx.workspace_id,
        channel_id=job.channel_id,
        content_job_id=job.id,
        storage=get_storage_provider(),
    )
    asset = await persist_media_asset(
        db,
        ctx=exec_ctx,
        scene_id=scene.id,
        provider="manual_upload_google_flow",
        asset_type=asset_type,
        filename=filename,
        data=raw_bytes,
        mime_type=mime,
        duration_sec=scene.estimated_duration_sec,
        licence_type="Operator Provided / Google Flow",
        prompt=scene.generation_prompt,
    )
    scene.selected_asset_id = asset.id
    scene.status = "VALIDATED"
    await invalidate_approvals_for_job(db, job.id, reason="Manual clip uploaded to scene")
    job.status = "QA_PENDING"
    await db.commit()
    return success_response(
        {
            "scene_id": str(scene.id),
            "asset_id": str(asset.id),
            "provider": asset.provider,
            "object_key": asset.object_key,
        }
    )


@router.get("/content/{content_id}/edl")
async def get_edl(
    content_id: UUID,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.VIEWER)),
    db: AsyncSession = Depends(get_db),
):
    await _ensure_ws_job(db, ctx.workspace_id, content_id)
    edl = await db.scalar(
        select(TimelineEdlVersion)
        .where(TimelineEdlVersion.content_job_id == content_id)
        .order_by(TimelineEdlVersion.version_number.desc())
        .limit(1)
    )
    if not edl:
        raise AppError("EDL_NOT_FOUND", "No timeline EDL found for this job.", status_code=404)
    return success_response(
        {
            "id": str(edl.id),
            "version_number": edl.version_number,
            "edl_blueprint": edl.edl_blueprint,
            "word_timestamps_count": len(edl.word_timestamps),
        }
    )


def _sign_asset_preview_url(asset_id: UUID, expires_in_sec: int = 3600) -> str:
    exp = int(time.time()) + expires_in_sec
    secret = get_settings().jwt_secret_key.encode("utf-8")
    sig = hmac.new(secret, f"{asset_id}:{exp}".encode(), hashlib.sha256).hexdigest()
    return f"/api/v1/assets/{asset_id}/preview?expires={exp}&sig={sig}"


@router.get("/assets/{asset_id}/preview")
async def get_asset_preview(
    asset_id: UUID,
    expires: int = Query(...),
    sig: str = Query(...),
    db: AsyncSession = Depends(get_db),
):
    if int(time.time()) > expires:
        raise AppError("PREVIEW_URL_EXPIRED", "Signed preview URL has expired.", status_code=403)
    secret = get_settings().jwt_secret_key.encode("utf-8")
    expected = hmac.new(secret, f"{asset_id}:{expires}".encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, sig):
        raise AppError("INVALID_SIGNATURE", "Invalid signed preview signature.", status_code=403)

    asset = await db.scalar(select(MediaAsset).where(MediaAsset.id == asset_id))
    if not asset:
        raise AppError("ASSET_NOT_FOUND", "Media asset not found.", status_code=404)
    data = await get_storage_provider().get_bytes(asset.object_key)
    return Response(
        content=data,
        media_type=asset.mime_type or "application/octet-stream",
        headers={"Accept-Ranges": "bytes"},
    )


@router.get("/content/{content_id}/renders")
async def get_renders(
    content_id: UUID,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.VIEWER)),
    db: AsyncSession = Depends(get_db),
):
    await _ensure_ws_job(db, ctx.workspace_id, content_id)
    renders = (
        await db.scalars(
            select(RenderJob)
            .where(RenderJob.content_job_id == content_id)
            .order_by(RenderJob.render_version.desc())
        )
    ).all()
    assets = (await db.scalars(select(MediaAsset).where(MediaAsset.content_job_id == content_id))).all()
    return success_response(
        {
            "renders": [
                {
                    "id": str(r.id),
                    "render_version": r.render_version,
                    "output_profile": r.output_profile,
                    "output_asset_id": str(r.output_asset_id) if r.output_asset_id else None,
                    "processing_log": r.processing_log,
                    "status": r.status,
                }
                for r in renders
            ],
            "assets": [
                {
                    "id": str(a.id),
                    "asset_type": a.asset_type,
                    "provider": a.provider,
                    "object_key": a.object_key,
                    "mime_type": a.mime_type,
                    "duration_sec": a.duration_sec,
                    "rights_status": a.rights_status,
                    "preview_url": _sign_asset_preview_url(a.id),
                }
                for a in assets
            ],
        }
    )


@router.get("/content/{content_id}/package")
async def get_package(
    content_id: UUID,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.VIEWER)),
    db: AsyncSession = Depends(get_db),
):
    await _ensure_ws_job(db, ctx.workspace_id, content_id)
    pkg = await db.scalar(
        select(PublishingPackage)
        .where(PublishingPackage.content_job_id == content_id)
        .order_by(PublishingPackage.version_number.desc())
        .limit(1)
    )
    if not pkg:
        raise AppError("PACKAGE_NOT_FOUND", "No publishing package found for this job.", status_code=404)
    return success_response(
        {
            "id": str(pkg.id),
            "version_number": pkg.version_number,
            "thumbnail_asset_id": str(pkg.thumbnail_asset_id) if pkg.thumbnail_asset_id else None,
            "seo_title": pkg.seo_title,
            "post_caption": pkg.post_caption,
            "tags": pkg.tags,
            "hashtags": pkg.hashtags,
            "chapters": pkg.chapters,
        }
    )


@router.patch("/content/{content_id}/package")
async def patch_package(
    content_id: UUID,
    payload: UpdatePackageRequest,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.EDITOR)),
    db: AsyncSession = Depends(get_db),
):
    job = await _ensure_ws_job(db, ctx.workspace_id, content_id)
    pkg = await db.scalar(
        select(PublishingPackage)
        .where(PublishingPackage.content_job_id == content_id)
        .order_by(PublishingPackage.version_number.desc())
        .limit(1)
    )
    if not pkg:
        raise AppError("PACKAGE_NOT_FOUND", "No publishing package found for this job.", status_code=404)

    new_pkg = PublishingPackage(
        content_job_id=job.id,
        version_number=pkg.version_number + 1,
        thumbnail_asset_id=pkg.thumbnail_asset_id,
        seo_title=payload.seo_title if payload.seo_title is not None else pkg.seo_title,
        post_caption=payload.post_caption if payload.post_caption is not None else pkg.post_caption,
        tags=payload.tags if payload.tags is not None else pkg.tags,
        hashtags=payload.hashtags if payload.hashtags is not None else pkg.hashtags,
        chapters=pkg.chapters,
    )
    db.add(new_pkg)
    # QA-07: Material edit invalidates prior approval and triggers revalidation.
    invalidated = await invalidate_approvals_for_job(db, job.id, reason="Publishing package edited")
    job.status = "QA_PENDING"
    await db.commit()
    await db.refresh(new_pkg)
    return success_response(
        {
            "id": str(new_pkg.id),
            "version_number": new_pkg.version_number,
            "seo_title": new_pkg.seo_title,
            "post_caption": new_pkg.post_caption,
            "hashtags": new_pkg.hashtags,
            "invalidated_approvals": invalidated,
        }
    )
