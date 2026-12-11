"""YouTube Analytics API adapter preserving platform definitions and availability states."""

import json
from typing import Any

import httpx

from app.core.security import CredentialCipher
from app.modules.channels.models import ConnectedAccount

YOUTUBE_METRICS_CATALOG: list[tuple[str, str, str]] = [
    ("views", "count", "YouTube video views"),
    ("impressions", "count", "YouTube thumbnail impressions"),
    ("impressions_ctr", "percent", "YouTube impressions click-through rate (%)"),
    ("watch_time_minutes", "minutes", "Estimated minutes watched"),
    ("average_view_duration_sec", "seconds", "Average view duration in seconds"),
    ("average_percentage_viewed", "percent", "Average percentage viewed (%)"),
    ("likes", "count", "YouTube video likes"),
    ("comments", "count", "YouTube video comments"),
    ("shares", "count", "YouTube video shares"),
    ("subscribers_gained", "count", "Net subscribers gained"),
]


class YouTubeAnalyticsAdapter:
    platform = "youtube"

    async def fetch_metrics(
        self,
        *,
        account: ConnectedAccount,
        platform_content_id: str,
        metrics_override: dict[str, Any] | None = None,
    ) -> dict[str, dict[str, Any]]:
        """Return normalized per-metric observations preserving UNAVAILABLE vs AVAILABLE."""
        raw_values: dict[str, Any] = {}
        if metrics_override is not None:
            raw_values = metrics_override
        else:
            creds = json.loads(CredentialCipher().decrypt(account.encrypted_credentials))
            access_token = creds.get("access_token", "")
            if not access_token:
                return {
                    name: {"value": None, "data_status": "PERMISSION_DENIED"}
                    for name, _, _ in YOUTUBE_METRICS_CATALOG
                }
            try:
                async with httpx.AsyncClient(timeout=20.0) as client:
                    resp = await client.get(
                        "https://youtubeanalytics.googleapis.com/v2/reports",
                        headers={"Authorization": f"Bearer {access_token}"},
                        params={
                            "ids": "channel==MINE",
                            "metrics": (
                                "views,estimatedMinutesWatched,averageViewDuration,"
                                "averageViewPercentage,likes,comments,shares,subscribersGained"
                            ),
                            "filters": f"video=={platform_content_id}",
                            "dimensions": "video",
                            "startDate": "2020-01-01",
                            "endDate": "2099-12-31",
                        },
                    )
                if resp.status_code in (401, 403):
                    return {
                        name: {"value": None, "data_status": "PERMISSION_DENIED"}
                        for name, _, _ in YOUTUBE_METRICS_CATALOG
                    }
                if resp.status_code == 429:
                    return {
                        name: {"value": None, "data_status": "RATE_LIMITED"}
                        for name, _, _ in YOUTUBE_METRICS_CATALOG
                    }
                resp.raise_for_status()
                rows = resp.json().get("rows") or []
                if rows:
                    row = rows[0]
                    raw_values = {
                        "views": row[1],
                        "watch_time_minutes": row[2],
                        "average_view_duration_sec": row[3],
                        "average_percentage_viewed": row[4],
                        "likes": row[5],
                        "comments": row[6],
                        "shares": row[7],
                        "subscribers_gained": row[8],
                    }
            except Exception:
                return {
                    name: {"value": None, "data_status": "SOURCE_ERROR"}
                    for name, _, _ in YOUTUBE_METRICS_CATALOG
                }

        normalized: dict[str, dict[str, Any]] = {}
        for metric_name, _, _ in YOUTUBE_METRICS_CATALOG:
            if metric_name not in raw_values or raw_values[metric_name] is None:
                normalized[metric_name] = {"value": None, "data_status": "UNAVAILABLE"}
            else:
                normalized[metric_name] = {
                    "value": float(raw_values[metric_name]),
                    "data_status": "AVAILABLE",
                }
        return normalized
