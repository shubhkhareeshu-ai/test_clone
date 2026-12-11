"""Search provider adapters (RSS/Public web + Stub)."""

from typing import Any
from xml.etree import ElementTree

import httpx

from app.integrations.base import SearchRequest
from app.integrations.llm.providers import ProviderCallError


class StubSearchProvider:
    def __init__(self, provider_id: str = "stub_search") -> None:
        self.provider_id = provider_id

    async def search(self, request: SearchRequest) -> list[dict[str, Any]]:
        return [
            {
                "title": f"Trending insight on {request.query}",
                "url": "https://example.com/trend-1",
                "snippet": f"Verified overview regarding {request.query}",
                "source": self.provider_id,
            }
        ][: request.limit]


class GoogleNewsRSSSearchProvider:
    """Permitted public Google News RSS feed search provider (no scraping)."""

    def __init__(self, provider_id: str = "google_news_rss", timeout_sec: float = 20.0) -> None:
        self.provider_id = provider_id
        self._timeout = timeout_sec

    async def search(self, request: SearchRequest) -> list[dict[str, Any]]:
        lang = "en-IN" if request.language == "en" else request.language
        params = {"q": request.query, "hl": lang, "gl": "IN", "ceid": "IN:en"}
        headers = {"User-Agent": "Mozilla/5.0 (compatible; AutonomousMediaStudio/1.0)"}
        try:
            async with httpx.AsyncClient(timeout=self._timeout, follow_redirects=True) as client:
                resp = await client.get(
                    "https://news.google.com/rss/search",
                    params=params,
                    headers=headers,
                )
        except (httpx.TimeoutException, httpx.ConnectError) as exc:
            raise ProviderCallError("timeout", f"RSS search failed: {exc}") from exc

        if resp.status_code >= 500:
            raise ProviderCallError("outage", f"RSS upstream error ({resp.status_code}).", resp.status_code)
        if resp.status_code >= 400:
            raise ProviderCallError(
                "invalid_response", f"RSS error ({resp.status_code}): {resp.text[:200]}", resp.status_code
            )
        if not resp.text.strip():
            raise ProviderCallError("invalid_response", "RSS endpoint returned empty body.")

        root = ElementTree.fromstring(resp.text)
        results: list[dict[str, Any]] = []
        for item in root.findall("./channel/item")[: request.limit]:
            results.append(
                {
                    "title": (item.findtext("title") or "").strip(),
                    "url": (item.findtext("link") or "").strip(),
                    "published_at": (item.findtext("pubDate") or "").strip(),
                    "snippet": (item.findtext("description") or "").strip(),
                    "source": self.provider_id,
                }
            )
        return results
