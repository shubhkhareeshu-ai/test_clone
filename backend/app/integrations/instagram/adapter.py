"""Instagram Graph API PlatformAdapter (Business/Creator Reels container publishing)."""

import asyncio
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlencode

import httpx

from app.core.exceptions import AppError
from app.core.security import CredentialCipher
from app.modules.channels.models import ConnectedAccount
from app.modules.content.models import ContentJob
from app.modules.production.models import PublishingPackage, RenderJob

IG_DAILY_POST_LIMIT = 25


@dataclass
class InstagramPublishOperation:
    account_id: str
    ig_user_id: str
    content_job_id: str
    video_url: str
    caption: str
    cover_url: str | None = None
    container_id: str | None = None


def build_instagram_oauth_url(*, app_id: str, redirect_uri: str, state: str) -> str:
    params = urlencode(
        {
            "client_id": app_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": "instagram_basic,instagram_content_publish,instagram_manage_insights,pages_show_list",
            "state": state,
        }
    )
    return f"https://www.facebook.com/v21.0/dialog/oauth?{params}"


class StubInstagramTransport:
    """Deterministic in-memory Instagram Graph API transport for offline testing."""

    def __init__(self, *, simulate_uncertain_once: bool = False) -> None:
        self.simulate_uncertain_once = simulate_uncertain_once
        self.containers: dict[str, dict[str, Any]] = {}
        self._failed_once = False

    async def create_reel_container(
        self, ig_user_id: str, video_url: str, caption: str, cover_url: str | None
    ) -> str:
        cid = f"ig_container_{len(self.containers) + 1}"
        self.containers[cid] = {
            "ig_user_id": ig_user_id,
            "video_url": video_url,
            "caption": caption,
            "status_code": "FINISHED",
            "published_media_id": None,
        }
        return cid

    async def get_container_status(self, container_id: str) -> str:
        return self.containers.get(container_id, {}).get("status_code", "ERROR")

    async def publish_container(self, ig_user_id: str, container_id: str) -> str:
        media_id = f"ig_reel_{container_id}"
        if self.simulate_uncertain_once and not self._failed_once:
            self._failed_once = True
            self.containers[container_id]["published_media_id"] = media_id
            raise TimeoutError("Simulated timeout after Meta accepted media_publish.")
        self.containers[container_id]["published_media_id"] = media_id
        return media_id

    async def lookup_container(self, container_id: str) -> dict[str, Any] | None:
        info = self.containers.get(container_id)
        if info and info.get("published_media_id"):
            mid = info["published_media_id"]
            return {
                "platform_content_id": mid,
                "status": "PUBLISHED",
                "permalink": f"https://instagram.com/reel/{mid}/",
            }
        return None


class InstagramPlatformAdapter:
    platform = "instagram"

    def __init__(self, transport: StubInstagramTransport | None = None) -> None:
        self.transport = transport

    async def validate_account(self, account: ConnectedAccount) -> bool:
        if account.platform != "instagram" or account.status != "CONNECTED":
            raise AppError(
                "ACCOUNT_INVALID",
                "Instagram Professional account is not connected or active.",
                status_code=400,
            )
        creds = json.loads(CredentialCipher().decrypt(account.encrypted_credentials))
        if not creds.get("access_token"):
            raise AppError("MISSING_OAUTH_TOKEN", "Instagram access token missing.", status_code=401)
        return True

    async def validate_media(
        self,
        job: ContentJob,
        render: RenderJob,
        package: PublishingPackage,
        video_url: str,
        account: ConnectedAccount | None = None,
    ) -> None:
        if render.status != "SUCCEEDED" or not render.output_asset_id:
            raise AppError(
                "MEDIA_NOT_READY", "A succeeded render is required before publishing.", status_code=400
            )
        if job.format != "9:16":
            raise AppError(
                "INSTAGRAM_FORMAT_INVALID",
                "Instagram Reels publishing requires 9:16 vertical format.",
                status_code=400,
            )
        if not (video_url.startswith("https://") or (self.transport and video_url.startswith("http"))):
            raise AppError(
                "INSTAGRAM_PUBLIC_HTTPS_REQUIRED",
                "Instagram Graph API requires a publicly reachable HTTPS video_url.",
                status_code=400,
            )
        if account is not None and account.daily_quota_used >= IG_DAILY_POST_LIMIT:
            raise AppError(
                "INSTAGRAM_QUOTA_EXHAUSTED",
                f"Instagram 24h publishing cap reached ({IG_DAILY_POST_LIMIT}).",
                status_code=429,
            )

    async def create_publish_operation(
        self,
        *,
        account: ConnectedAccount,
        job: ContentJob,
        package: PublishingPackage,
        video_url: str,
        cover_url: str | None = None,
    ) -> InstagramPublishOperation:
        op = InstagramPublishOperation(
            account_id=str(account.id),
            ig_user_id=account.external_account_id,
            content_job_id=str(job.id),
            video_url=video_url,
            caption=package.post_caption[:2200],
            cover_url=cover_url,
        )
        if self.transport:
            op.container_id = await self.transport.create_reel_container(
                op.ig_user_id, op.video_url, op.caption, op.cover_url
            )
        else:
            creds = json.loads(CredentialCipher().decrypt(account.encrypted_credentials))
            op.container_id = await self._create_live_container(creds["access_token"], op)
        return op

    async def execute_publish(
        self,
        *,
        account: ConnectedAccount,
        operation: InstagramPublishOperation,
    ) -> dict[str, Any]:
        if not operation.container_id:
            raise AppError("MISSING_IG_CONTAINER", "Instagram media container ID missing.", status_code=400)

        if self.transport:
            status_code = await self.transport.get_container_status(operation.container_id)
            if status_code != "FINISHED":
                raise AppError("IG_CONTAINER_NOT_READY", f"Container status: {status_code}", status_code=409)
            media_id = await self.transport.publish_container(operation.ig_user_id, operation.container_id)
        else:
            creds = json.loads(CredentialCipher().decrypt(account.encrypted_credentials))
            await self._poll_live_container(creds["access_token"], operation.container_id)
            media_id = await self._publish_live_container(
                creds["access_token"], operation.ig_user_id, operation.container_id
            )

        return {
            "platform_content_id": media_id,
            "status": "PUBLISHED",
            "permalink": f"https://instagram.com/reel/{media_id}/",
            "quota_units_charged": 1,
            "published_at": datetime.now(UTC),
        }

    async def reconcile(self, container_id: str | None) -> dict[str, Any] | None:
        if self.transport and container_id:
            return await self.transport.lookup_container(container_id)
        return None

    async def _create_live_container(self, access_token: str, op: InstagramPublishOperation) -> str:
        params: dict[str, Any] = {
            "media_type": "REELS",
            "video_url": op.video_url,
            "caption": op.caption,
            "access_token": access_token,
        }
        if op.cover_url:
            params["cover_url"] = op.cover_url
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                f"https://graph.facebook.com/v21.0/{op.ig_user_id}/media",
                data=params,
            )
            resp.raise_for_status()
            return resp.json()["id"]

    async def _poll_live_container(self, access_token: str, container_id: str) -> None:
        async with httpx.AsyncClient(timeout=20.0) as client:
            for attempt in range(8):
                resp = await client.get(
                    f"https://graph.facebook.com/v21.0/{container_id}",
                    params={"fields": "status_code", "access_token": access_token},
                )
                resp.raise_for_status()
                code = resp.json().get("status_code")
                if code == "FINISHED":
                    return
                if code == "ERROR":
                    raise AppError("IG_CONTAINER_FAILED", "Instagram media container processing failed.")
                await asyncio.sleep(min(30, 2 ** (attempt + 1)))
        raise AppError("IG_CONTAINER_TIMEOUT", "Instagram container processing timed out.")

    async def _publish_live_container(self, access_token: str, ig_user_id: str, container_id: str) -> str:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                f"https://graph.facebook.com/v21.0/{ig_user_id}/media_publish",
                data={"creation_id": container_id, "access_token": access_token},
            )
            resp.raise_for_status()
            return resp.json()["id"]
