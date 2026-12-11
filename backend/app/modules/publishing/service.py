"""Publishing service enforcing approval locks, idempotency, quota limits, and reconciliation."""

from datetime import UTC, datetime
from uuid import UUID

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.integrations.instagram.adapter import InstagramPlatformAdapter
from app.integrations.storage.providers import StorageBackend, get_storage_provider
from app.integrations.youtube.adapter import YouTubePlatformAdapter, next_quota_reset
from app.modules.approvals.models import Approval
from app.modules.channels.models import ConnectedAccount
from app.modules.content.models import ContentJob
from app.modules.production.models import MediaAsset, PublishingPackage, RenderJob
from app.modules.publishing.models import PublishingRecord
from app.modules.users.audit_models import AuditLog


async def publish_content_job(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    content_job_id: UUID,
    connected_account_id: UUID,
    scheduled_at: datetime | None = None,
    youtube_adapter: YouTubePlatformAdapter | None = None,
    instagram_adapter: InstagramPlatformAdapter | None = None,
    storage: StorageBackend | None = None,
    public_media_base_url: str | None = None,
) -> PublishingRecord:
    """Publish an approved content version to YouTube or Instagram safely."""
    job = await db.scalar(
        select(ContentJob).where(
            ContentJob.id == content_job_id,
            ContentJob.workspace_id == workspace_id,
        )
    )
    if not job:
        raise AppError("CONTENT_JOB_NOT_FOUND", "Content job not found.", status_code=404)

    account = await db.scalar(
        select(ConnectedAccount).where(
            ConnectedAccount.id == connected_account_id,
            ConnectedAccount.workspace_id == workspace_id,
        )
    )
    if not account:
        raise AppError("ACCOUNT_NOT_FOUND", "Connected account not found.", status_code=404)

    render = await db.scalar(
        select(RenderJob)
        .where(RenderJob.content_job_id == job.id)
        .order_by(RenderJob.render_version.desc())
        .limit(1)
    )
    package = await db.scalar(
        select(PublishingPackage)
        .where(PublishingPackage.content_job_id == job.id)
        .order_by(PublishingPackage.version_number.desc())
        .limit(1)
    )
    if not render or not package or render.status != "SUCCEEDED":
        raise AppError("MEDIA_NOT_READY", "Succeeded render and packaging are required.", status_code=400)

    version_ref = f"render_v{render.render_version}_pkg_v{package.version_number}"
    idempotency_key = f"{job.id}:{account.id}:{version_ref}"
    existing = await db.scalar(
        select(PublishingRecord).where(PublishingRecord.idempotency_key == idempotency_key)
    )
    if existing:
        if existing.status in {"PUBLISHED", "SCHEDULED"}:
            return existing
        if existing.status == "UNCERTAIN":
            raise AppError(
                "RECONCILIATION_REQUIRED",
                "Prior publish outcome is UNCERTAIN; run reconcile before retrying.",
                status_code=409,
            )

    approval = await db.scalar(
        select(Approval)
        .where(
            Approval.content_job_id == job.id,
            Approval.content_version_ref == version_ref,
            Approval.decision == "APPROVED",
        )
        .order_by(Approval.created_at.desc())
        .limit(1)
    )
    if job.status not in {"APPROVED", "PUBLISHED"} or not approval:
        raise AppError(
            "APPROVAL_REQUIRED",
            f"Version '{version_ref}' is not approved for publishing (job status: {job.status}).",
            status_code=409,
        )

    store = storage or get_storage_provider()
    output_asset = await db.scalar(select(MediaAsset).where(MediaAsset.id == render.output_asset_id))
    thumb_asset = (
        await db.scalar(select(MediaAsset).where(MediaAsset.id == package.thumbnail_asset_id))
        if package.thumbnail_asset_id
        else None
    )
    if not output_asset:
        raise AppError("RENDER_ASSET_MISSING", "Rendered MP4 asset not found.", status_code=404)

    record = existing or PublishingRecord(
        workspace_id=workspace_id,
        content_job_id=job.id,
        connected_account_id=account.id,
        approval_id=approval.id,
        content_version_ref=version_ref,
        platform=account.platform,
        idempotency_key=idempotency_key,
        scheduled_at=scheduled_at,
        status="UPLOADING",
    )
    if not existing:
        db.add(record)
        await db.flush()

    if account.platform == "youtube":
        adapter = youtube_adapter or YouTubePlatformAdapter()
        await adapter.validate_account(account)
        await adapter.validate_media(job, render, package, account=account)
        video_bytes = await store.get_bytes(output_asset.object_key)
        thumb_bytes = await store.get_bytes(thumb_asset.object_key) if thumb_asset else None
        op = await adapter.create_publish_operation(
            account=account,
            job=job,
            package=package,
            video_bytes=video_bytes,
            thumbnail_bytes=thumb_bytes,
            scheduled_at=scheduled_at,
        )
        record.external_upload_session_id = op.session_uri
        await db.commit()

        try:
            res = await adapter.execute_publish(account=account, operation=op)
        except (TimeoutError, httpx.TimeoutException) as exc:
            record.status = "UNCERTAIN"
            record.last_error = str(exc)
            await db.commit()
            await db.refresh(record)
            return record
        except Exception as exc:
            record.status = "FAILED"
            record.last_error = str(exc)
            await db.commit()
            raise

    elif account.platform == "instagram":
        adapter = instagram_adapter or InstagramPlatformAdapter()
        await adapter.validate_account(account)
        signed_url = await store.get_presigned_url(output_asset.object_key, expires_in_sec=900)
        if public_media_base_url:
            signed_url = signed_url.replace("http://localhost:8000", public_media_base_url.rstrip("/"))
        cover_url = (
            await store.get_presigned_url(thumb_asset.object_key, expires_in_sec=900) if thumb_asset else None
        )
        if cover_url and public_media_base_url:
            cover_url = cover_url.replace("http://localhost:8000", public_media_base_url.rstrip("/"))

        await adapter.validate_media(job, render, package, video_url=signed_url, account=account)
        op = await adapter.create_publish_operation(
            account=account,
            job=job,
            package=package,
            video_url=signed_url,
            cover_url=cover_url,
        )
        record.external_upload_session_id = op.container_id
        await db.commit()

        try:
            res = await adapter.execute_publish(account=account, operation=op)
        except (TimeoutError, httpx.TimeoutException) as exc:
            record.status = "UNCERTAIN"
            record.last_error = str(exc)
            await db.commit()
            await db.refresh(record)
            return record
        except Exception as exc:
            record.status = "FAILED"
            record.last_error = str(exc)
            await db.commit()
            raise
    else:
        raise AppError("UNSUPPORTED_PLATFORM", f"Unsupported platform '{account.platform}'.", status_code=400)

    record.platform_content_id = res["platform_content_id"]
    record.status = res["status"]
    record.permalink = res["permalink"]
    record.published_at = res.get("published_at")
    record.quota_units_charged = int(res.get("quota_units_charged", 0))
    record.last_error = None

    account.daily_quota_used += record.quota_units_charged
    if not account.quota_reset_at:
        account.quota_reset_at = next_quota_reset()

    if record.status == "PUBLISHED":
        job.status = "PUBLISHED"

    db.add(
        AuditLog(
            actor_type="agent",
            actor_id="publishing_agent",
            action="publishing.completed",
            resource_type="publishing_record",
            resource_id=str(record.id),
            details={
                "platform": record.platform,
                "platform_content_id": record.platform_content_id,
                "version_ref": version_ref,
            },
        )
    )
    await db.commit()
    await db.refresh(record)
    return record


async def reconcile_publishing_record(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    publishing_id: UUID,
    youtube_adapter: YouTubePlatformAdapter | None = None,
    instagram_adapter: InstagramPlatformAdapter | None = None,
) -> PublishingRecord:
    """Resolve an UNCERTAIN publish attempt by checking platform state before retrying."""
    record = await db.scalar(
        select(PublishingRecord).where(
            PublishingRecord.id == publishing_id,
            PublishingRecord.workspace_id == workspace_id,
        )
    )
    if not record:
        raise AppError("PUBLISHING_RECORD_NOT_FOUND", "Publishing record not found.", status_code=404)
    if record.status == "PUBLISHED":
        return record

    lookup: dict | None = None
    if record.platform == "youtube" and youtube_adapter:
        lookup = await youtube_adapter.reconcile(record.external_upload_session_id)
    elif record.platform == "instagram" and instagram_adapter:
        lookup = await instagram_adapter.reconcile(record.external_upload_session_id)

    if lookup:
        record.platform_content_id = lookup.get("video_id") or lookup.get("platform_content_id")
        record.status = "PUBLISHED"
        record.permalink = lookup.get("permalink", "")
        record.published_at = datetime.now(UTC)
        record.last_error = None

        job = await db.scalar(select(ContentJob).where(ContentJob.id == record.content_job_id))
        if job:
            job.status = "PUBLISHED"
    else:
        record.status = "FAILED"
        record.last_error = "Reconciliation found no published artifact on platform; safe to retry."

    await db.commit()
    await db.refresh(record)
    return record


async def list_publishing_records(db: AsyncSession, workspace_id: UUID) -> list[PublishingRecord]:
    return list(
        (
            await db.scalars(
                select(PublishingRecord)
                .where(PublishingRecord.workspace_id == workspace_id)
                .order_by(PublishingRecord.created_at.desc())
            )
        ).all()
    )
