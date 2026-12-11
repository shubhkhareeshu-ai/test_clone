"""YouTube Data API v3 PlatformAdapter (OAuth, resumable upload, quota guard, reconciliation)."""

import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlencode

import httpx

from app.core.exceptions import AppError
from app.core.security import CredentialCipher
from app.modules.channels.models import ConnectedAccount
from app.modules.content.models import ContentJob
from app.modules.production.models import PublishingPackage, RenderJob

YOUTUBE_DEFAULT_DAILY_QUOTA = 10_000
YOUTUBE_VIDEO_INSERT_UNITS = 1_600
YOUTUBE_THUMBNAIL_SET_UNITS = 50


@dataclass
class YouTubePublishOperation:
    account_id: str
    content_job_id: str
    title: str
    description: str
    tags: list[str]
    is_short: bool
    scheduled_at: datetime | None
    video_bytes: bytes
    thumbnail_bytes: bytes | None
    session_uri: str | None = None
    quota_cost: int = YOUTUBE_VIDEO_INSERT_UNITS + YOUTUBE_THUMBNAIL_SET_UNITS


def build_youtube_oauth_url(*, client_id: str, redirect_uri: str, state: str) -> str:
    params = urlencode(
        {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/yt-analytics.readonly",
            "access_type": "offline",
            "prompt": "consent",
            "state": state,
        }
    )
    return f"https://accounts.google.com/o/oauth2/v2/auth?{params}"


class StubYouTubeTransport:
    """Deterministic in-memory YouTube transport for offline testing."""

    def __init__(self, *, simulate_uncertain_once: bool = False) -> None:
        self.simulate_uncertain_once = simulate_uncertain_once
        self.uploaded_sessions: dict[str, dict[str, Any]] = {}
        self._failed_once = False

    async def start_resumable_session(self, metadata: dict[str, Any]) -> str:
        session_id = f"yt-session-{len(self.uploaded_sessions) + 1}"
        self.uploaded_sessions[session_id] = {"metadata": metadata, "published": False}
        return session_id

    async def upload_bytes(self, session_uri: str, video_bytes: bytes) -> dict[str, Any]:
        if self.simulate_uncertain_once and not self._failed_once:
            self._failed_once = True
            # Platform actually received the video, but client lost the HTTP response!
            self.uploaded_sessions[session_uri]["published"] = True
            self.uploaded_sessions[session_uri]["video_id"] = f"yt_vid_{session_uri}"
            raise TimeoutError("Simulated network timeout after YouTube accepted upload.")

        video_id = f"yt_vid_{session_uri}"
        self.uploaded_sessions[session_uri]["published"] = True
        self.uploaded_sessions[session_uri]["video_id"] = video_id
        return {"id": video_id, "status": {"uploadStatus": "processed"}}

    async def set_thumbnail(self, video_id: str, thumbnail_bytes: bytes) -> None:
        return None

    async def lookup_by_session(self, session_uri: str) -> dict[str, Any] | None:
        info = self.uploaded_sessions.get(session_uri)
        if info and info.get("published"):
            return {
                "video_id": info["video_id"],
                "status": "PUBLISHED",
                "permalink": f"https://youtube.com/watch?v={info['video_id']}",
            }
        return None


class YouTubePlatformAdapter:
    platform = "youtube"

    def __init__(self, transport: StubYouTubeTransport | None = None) -> None:
        self.transport = transport

    async def validate_account(self, account: ConnectedAccount) -> bool:
        if account.platform != "youtube" or account.status != "CONNECTED":
            raise AppError("ACCOUNT_INVALID", "YouTube account is not connected or active.", status_code=400)
        creds = json.loads(CredentialCipher().decrypt(account.encrypted_credentials))
        if not creds.get("access_token"):
            raise AppError("MISSING_OAUTH_TOKEN", "YouTube access token missing.", status_code=401)
        return True

    async def validate_media(
        self,
        job: ContentJob,
        render: RenderJob,
        package: PublishingPackage,
        daily_quota_limit: int = YOUTUBE_DEFAULT_DAILY_QUOTA,
        account: ConnectedAccount | None = None,
    ) -> None:
        if render.status != "SUCCEEDED" or not render.output_asset_id:
            raise AppError(
                "MEDIA_NOT_READY", "A succeeded render is required before publishing.", status_code=400
            )
        if not package.seo_title:
            raise AppError("METADATA_MISSING", "SEO title is required for YouTube upload.", status_code=400)
        if account is not None:
            now = datetime.now(UTC)
            used = account.daily_quota_used
            if account.quota_reset_at:
                reset_at = (
                    account.quota_reset_at.replace(tzinfo=UTC)
                    if account.quota_reset_at.tzinfo is None
                    else account.quota_reset_at
                )
                if now >= reset_at:
                    used = 0
            cost = YOUTUBE_VIDEO_INSERT_UNITS + YOUTUBE_THUMBNAIL_SET_UNITS
            if used + cost > daily_quota_limit:
                raise AppError(
                    "YOUTUBE_QUOTA_EXHAUSTED",
                    f"YouTube daily quota exhausted ({used}/{daily_quota_limit} units used).",
                    status_code=429,
                )

    async def create_publish_operation(
        self,
        *,
        account: ConnectedAccount,
        job: ContentJob,
        package: PublishingPackage,
        video_bytes: bytes,
        thumbnail_bytes: bytes | None,
        scheduled_at: datetime | None = None,
    ) -> YouTubePublishOperation:
        is_short = job.format == "9:16"
        title = package.seo_title
        if is_short and "#Shorts" not in title:
            title = f"{title[:90]} #Shorts"
        op = YouTubePublishOperation(
            account_id=str(account.id),
            content_job_id=str(job.id),
            title=title,
            description=package.post_caption,
            tags=[str(t) for t in (package.tags or [])],
            is_short=is_short,
            scheduled_at=scheduled_at,
            video_bytes=video_bytes,
            thumbnail_bytes=thumbnail_bytes,
        )
        if self.transport:
            op.session_uri = await self.transport.start_resumable_session(
                {"title": op.title, "tags": op.tags, "scheduled_at": str(scheduled_at)}
            )
        else:
            creds = json.loads(CredentialCipher().decrypt(account.encrypted_credentials))
            op.session_uri = await self._init_live_resumable_session(creds["access_token"], op)
        return op

    async def execute_publish(
        self,
        *,
        account: ConnectedAccount,
        operation: YouTubePublishOperation,
    ) -> dict[str, Any]:
        if not operation.session_uri:
            raise AppError("MISSING_UPLOAD_SESSION", "Resumable upload session URI missing.", status_code=400)

        if self.transport:
            res = await self.transport.upload_bytes(operation.session_uri, operation.video_bytes)
            video_id = res["id"]
            if operation.thumbnail_bytes and not operation.is_short:
                await self.transport.set_thumbnail(video_id, operation.thumbnail_bytes)
        else:
            creds = json.loads(CredentialCipher().decrypt(account.encrypted_credentials))
            video_id = await self._upload_live_bytes(
                creds["access_token"],
                operation.session_uri,
                operation.video_bytes,
            )

        status = "SCHEDULED" if operation.scheduled_at else "PUBLISHED"
        permalink = (
            f"https://youtube.com/shorts/{video_id}"
            if operation.is_short
            else f"https://youtube.com/watch?v={video_id}"
        )
        return {
            "platform_content_id": video_id,
            "status": status,
            "permalink": permalink,
            "quota_units_charged": operation.quota_cost,
            "published_at": datetime.now(UTC) if status == "PUBLISHED" else None,
        }

    async def reconcile(self, session_uri: str | None) -> dict[str, Any] | None:
        if self.transport and session_uri:
            return await self.transport.lookup_by_session(session_uri)
        return None

    async def _init_live_resumable_session(self, access_token: str, op: YouTubePublishOperation) -> str:
        body: dict[str, Any] = {
            "snippet": {
                "title": op.title,
                "description": op.description,
                "tags": op.tags,
            },
            "status": {
                "privacyStatus": "private" if op.scheduled_at else "public",
            },
        }
        if op.scheduled_at:
            body["status"]["publishAt"] = op.scheduled_at.astimezone(UTC).isoformat()

        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                "https://www.googleapis.com/upload/youtube/v3/videos",
                params={"uploadType": "resumable", "part": "snippet,status"},
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "X-Upload-Content-Length": str(len(op.video_bytes)),
                    "X-Upload-Content-Type": "video/mp4",
                },
                json=body,
            )
            resp.raise_for_status()
            return resp.headers["Location"]

    async def _upload_live_bytes(self, access_token: str, session_uri: str, video_bytes: bytes) -> str:
        async with httpx.AsyncClient(timeout=180.0) as client:
            resp = await client.put(
                session_uri,
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Content-Type": "video/mp4",
                },
                content=video_bytes,
            )
            resp.raise_for_status()
            return resp.json()["id"]


def next_quota_reset() -> datetime:
    now = datetime.now(UTC)
    return (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
