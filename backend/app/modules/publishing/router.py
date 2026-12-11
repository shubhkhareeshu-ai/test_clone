"""Publishing, OAuth initiation, reconciliation, and signed storage delivery routes."""

import hashlib
import hmac
import time
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import WorkspaceContext, require_role
from app.core.database import get_db
from app.core.exceptions import AppError
from app.core.permissions import WorkspaceRole
from app.core.responses import success_response
from app.integrations.instagram.adapter import (
    InstagramPlatformAdapter,
    StubInstagramTransport,
    build_instagram_oauth_url,
)
from app.integrations.storage.providers import get_storage_provider
from app.integrations.youtube.adapter import (
    StubYouTubeTransport,
    YouTubePlatformAdapter,
    build_youtube_oauth_url,
)
from app.modules.publishing.models import PublishingRecord
from app.modules.publishing.service import (
    list_publishing_records,
    publish_content_job,
    reconcile_publishing_record,
)

router = APIRouter(tags=["Publishing"])


class PublishTriggerRequest(BaseModel):
    connected_account_id: UUID
    scheduled_at: datetime | None = None
    public_media_base_url: str | None = None
    use_stub_transport: bool = False


def _pub_to_dict(r: PublishingRecord) -> dict:
    return {
        "id": str(r.id),
        "content_job_id": str(r.content_job_id),
        "connected_account_id": str(r.connected_account_id),
        "content_version_ref": r.content_version_ref,
        "platform": r.platform,
        "idempotency_key": r.idempotency_key,
        "platform_content_id": r.platform_content_id,
        "external_upload_session_id": r.external_upload_session_id,
        "status": r.status,
        "scheduled_at": r.scheduled_at.isoformat() if r.scheduled_at else None,
        "published_at": r.published_at.isoformat() if r.published_at else None,
        "permalink": r.permalink,
        "quota_units_charged": r.quota_units_charged,
        "last_error": r.last_error,
        "created_at": r.created_at.isoformat(),
    }


@router.get("/publishing")
async def get_publishing_list(
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.VIEWER)),
    db: AsyncSession = Depends(get_db),
):
    rows = await list_publishing_records(db, ctx.workspace_id)
    return success_response([_pub_to_dict(r) for r in rows])


@router.post("/content/{content_id}/publish", status_code=status.HTTP_201_CREATED)
async def post_publish_content(
    content_id: UUID,
    payload: PublishTriggerRequest,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    yt = YouTubePlatformAdapter(StubYouTubeTransport()) if payload.use_stub_transport else None
    ig = InstagramPlatformAdapter(StubInstagramTransport()) if payload.use_stub_transport else None

    rec = await publish_content_job(
        db,
        workspace_id=ctx.workspace_id,
        content_job_id=content_id,
        connected_account_id=payload.connected_account_id,
        scheduled_at=payload.scheduled_at,
        youtube_adapter=yt,
        instagram_adapter=ig,
        public_media_base_url=payload.public_media_base_url,
    )
    return success_response(_pub_to_dict(rec))


@router.get("/publishing/{publishing_id}")
async def get_publishing_detail(
    publishing_id: UUID,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.VIEWER)),
    db: AsyncSession = Depends(get_db),
):
    rec = await db.scalar(
        select(PublishingRecord).where(
            PublishingRecord.id == publishing_id,
            PublishingRecord.workspace_id == ctx.workspace_id,
        )
    )
    if not rec:
        raise AppError("PUBLISHING_RECORD_NOT_FOUND", "Publishing record not found.", status_code=404)
    return success_response(_pub_to_dict(rec))


@router.post("/publishing/{publishing_id}/reconcile")
async def post_reconcile(
    publishing_id: UUID,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    rec = await reconcile_publishing_record(
        db,
        workspace_id=ctx.workspace_id,
        publishing_id=publishing_id,
    )
    return success_response(_pub_to_dict(rec))


@router.get("/accounts/oauth/{platform}/start")
async def get_oauth_start_url(
    platform: str,
    redirect_uri: str = Query(default="http://localhost:8000/api/v1/accounts/oauth/callback"),
    client_id: str = Query(default="configure-client-id"),
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.ADMIN)),
):
    state = f"{ctx.workspace_id}:{platform}"
    if platform == "youtube":
        url = build_youtube_oauth_url(client_id=client_id, redirect_uri=redirect_uri, state=state)
    elif platform == "instagram":
        url = build_instagram_oauth_url(app_id=client_id, redirect_uri=redirect_uri, state=state)
    else:
        raise AppError("UNSUPPORTED_PLATFORM", f"Unsupported OAuth platform '{platform}'.", status_code=400)
    return success_response({"platform": platform, "authorization_url": url, "state": state})


@router.get("/storage/signed/{key:path}")
async def get_signed_media_object(
    key: str,
    expires: int = Query(...),
    sig: str = Query(...),
):
    if int(time.time()) > expires:
        raise AppError("SIGNED_URL_EXPIRED", "Signed media URL has expired.", status_code=403)
    msg = f"{key}:{expires}".encode()
    expected = hmac.new(b"local-dev-signing-secret", msg, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, sig):
        raise AppError("INVALID_SIGNATURE", "Invalid signed URL signature.", status_code=403)

    data = await get_storage_provider().get_bytes(key)
    return Response(content=data, media_type="application/octet-stream")
