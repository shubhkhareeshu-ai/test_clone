"""Stock video clips provider adapters (Pexels, Stub)."""

from typing import Any

import httpx

from app.integrations.base import StockMediaRequest
from app.integrations.llm.providers import ProviderCallError


class StubStockMediaProvider:
    def __init__(self, provider_id: str = "stub_stock") -> None:
        self.provider_id = provider_id

    async def search_clips(self, request: StockMediaRequest) -> list[dict[str, Any]]:
        width, height = (1920, 1080) if request.aspect_ratio == "16:9" else (1080, 1920)
        return [
            {
                "external_id": f"stub-clip-{i}",
                "provider_id": self.provider_id,
                "url": f"https://example.com/stock/{i}.mp4",
                "width": width,
                "height": height,
                "duration_sec": 8,
                "licence": "Royalty-Free Stub",
                "query": request.query,
            }
            for i in range(1, min(request.limit, 3) + 1)
        ]


class PexelsStockProvider:
    """Pexels Video Search API adapter."""

    def __init__(self, *, api_key: str, provider_id: str = "pexels_stock", timeout_sec: float = 30.0) -> None:
        self.provider_id = provider_id
        self._api_key = api_key
        self._timeout = timeout_sec

    async def search_clips(self, request: StockMediaRequest) -> list[dict[str, Any]]:
        if not self._api_key:
            raise ProviderCallError("invalid_credentials", "PEXELS_API_KEY is not configured.", 401)
        orientation = "landscape" if request.aspect_ratio == "16:9" else "portrait"
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                resp = await client.get(
                    "https://api.pexels.com/videos/search",
                    headers={"Authorization": self._api_key},
                    params={
                        "query": request.query,
                        "orientation": orientation,
                        "per_page": request.limit,
                    },
                )
        except httpx.TimeoutException as exc:
            raise ProviderCallError("timeout", "Pexels request timed out.") from exc

        if resp.status_code in (401, 403):
            raise ProviderCallError("invalid_credentials", "Pexels credentials rejected.", resp.status_code)
        if resp.status_code == 429:
            raise ProviderCallError("rate_limit", "Pexels rate limit exceeded.", 429)
        if resp.status_code >= 500:
            raise ProviderCallError("outage", f"Pexels outage ({resp.status_code}).", resp.status_code)
        if resp.status_code >= 400:
            raise ProviderCallError(
                "invalid_response", f"Pexels error ({resp.status_code}): {resp.text[:250]}", resp.status_code
            )

        videos = resp.json().get("videos") or []
        clips: list[dict[str, Any]] = []
        for vid in videos:
            files = sorted(
                vid.get("video_files") or [],
                key=lambda f: int(f.get("width") or 0),
                reverse=True,
            )
            if not files:
                continue
            best = files[0]
            clips.append(
                {
                    "external_id": str(vid.get("id")),
                    "provider_id": self.provider_id,
                    "url": best.get("link"),
                    "width": best.get("width"),
                    "height": best.get("height"),
                    "duration_sec": vid.get("duration", 5),
                    "licence": "Pexels License",
                    "author": (vid.get("user") or {}).get("name", ""),
                }
            )
        return clips


class PixabayStockProvider:
    """Pixabay free Stock Video Search API adapter ($0 cost)."""

    def __init__(
        self, *, api_key: str, provider_id: str = "pixabay_stock", timeout_sec: float = 30.0
    ) -> None:
        self.provider_id = provider_id
        self._api_key = api_key
        self._timeout = timeout_sec

    async def search_clips(self, request: StockMediaRequest) -> list[dict[str, Any]]:
        if not self._api_key:
            raise ProviderCallError("invalid_credentials", "PIXABAY_API_KEY is not configured.", 401)
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                resp = await client.get(
                    "https://pixabay.com/api/videos/",
                    params={"key": self._api_key, "q": request.query, "per_page": request.limit},
                )
        except httpx.TimeoutException as exc:
            raise ProviderCallError("timeout", "Pixabay request timed out.") from exc

        if resp.status_code in (401, 403):
            raise ProviderCallError("invalid_credentials", "Pixabay key rejected.", resp.status_code)
        if resp.status_code == 429:
            raise ProviderCallError("rate_limit", "Pixabay rate limit exceeded.", 429)
        if resp.status_code >= 500:
            raise ProviderCallError("outage", f"Pixabay error ({resp.status_code}).", resp.status_code)
        if resp.status_code >= 400:
            raise ProviderCallError(
                "invalid_response",
                f"Pixabay error ({resp.status_code}): {resp.text[:250]}",
                resp.status_code,
            )

        clips: list[dict[str, Any]] = []
        for hit in resp.json().get("hits") or []:
            vids = hit.get("videos") or {}
            chosen = vids.get("large") or vids.get("medium") or {}
            if not chosen.get("url"):
                continue
            clips.append(
                {
                    "external_id": f"pixabay-{hit.get('id')}",
                    "provider_id": self.provider_id,
                    "url": chosen["url"],
                    "width": chosen.get("width", 1920),
                    "height": chosen.get("height", 1080),
                    "duration_sec": hit.get("duration", 6),
                    "licence": "Pixabay Content License",
                    "author": hit.get("user", ""),
                }
            )
        return clips


class WikimediaCommonsProvider:
    """Wikimedia Commons zero-key public domain media search adapter ($0 cost, no API key required)."""

    def __init__(self, provider_id: str = "wikimedia_commons", timeout_sec: float = 20.0) -> None:
        self.provider_id = provider_id
        self._timeout = timeout_sec

    async def search_clips(self, request: StockMediaRequest) -> list[dict[str, Any]]:
        headers = {
            "User-Agent": (
                "AutonomousMediaStudio/1.0 "
                "(https://github.com/shubhkhareeshu-ai/test_clone; studio@example.com)"
            )
        }
        try:
            async with httpx.AsyncClient(timeout=self._timeout, follow_redirects=True) as client:
                resp = await client.get(
                    "https://commons.wikimedia.org/w/api.php",
                    params={
                        "action": "query",
                        "generator": "search",
                        "gsrsearch": f"{request.query} filetype:video",
                        "gsrnamespace": 6,
                        "gsrlimit": request.limit,
                        "prop": "imageinfo",
                        "iiprop": "url|size|mime",
                        "format": "json",
                    },
                    headers=headers,
                )
        except (httpx.TimeoutException, httpx.ConnectError) as exc:
            raise ProviderCallError("outage", f"Wikimedia unreachable: {exc}") from exc

        if resp.status_code >= 500:
            raise ProviderCallError("outage", "Wikimedia server error.", resp.status_code)
        if resp.status_code >= 400:
            raise ProviderCallError(
                "invalid_response",
                f"Wikimedia error ({resp.status_code}): {resp.text[:250]}",
                resp.status_code,
            )

        pages = (resp.json().get("query", {}).get("pages") or {}).values()
        clips: list[dict[str, Any]] = []
        for p in pages:
            infos = p.get("imageinfo") or []
            direct_url = infos[0].get("url") if infos else None
            fallback_url = (
                f"https://commons.wikimedia.org/wiki/{str(p.get('title', '')).replace(' ', '_')}"
            )
            clips.append(
                {
                    "external_id": f"wm-{p.get('pageid')}",
                    "provider_id": self.provider_id,
                    "url": direct_url or fallback_url,
                    "width": (infos[0].get("width") if infos else None)
                    or (1920 if request.aspect_ratio == "16:9" else 1080),
                    "height": (infos[0].get("height") if infos else None)
                    or (1080 if request.aspect_ratio == "16:9" else 1920),
                    "duration_sec": 6,
                    "licence": "Creative Commons / Public Domain",
                    "title": p.get("title", ""),
                }
            )
        return clips
