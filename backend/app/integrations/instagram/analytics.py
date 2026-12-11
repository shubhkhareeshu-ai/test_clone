"""Instagram Insights API adapter preserving platform-specific metric definitions."""

import json
from typing import Any

import httpx

from app.core.security import CredentialCipher
from app.modules.channels.models import ConnectedAccount

INSTAGRAM_METRICS_CATALOG: list[tuple[str, str, str]] = [
    ("plays", "count", "Instagram Reels plays"),
    ("reach", "count", "Instagram unique accounts reached"),
    ("likes", "count", "Instagram likes"),
    ("comments", "count", "Instagram comments"),
    ("shares", "count", "Instagram shares"),
    ("saves", "count", "Instagram saves"),
    ("ig_reels_avg_watch_time_sec", "seconds", "Instagram Reels average watch time (seconds)"),
]


class InstagramInsightsAdapter:
    platform = "instagram"

    async def fetch_metrics(
        self,
        *,
        account: ConnectedAccount,
        platform_content_id: str,
        metrics_override: dict[str, Any] | None = None,
    ) -> dict[str, dict[str, Any]]:
        """Return IG-specific insights without conflating them with YouTube metric definitions."""
        raw_values: dict[str, Any] = {}
        if metrics_override is not None:
            raw_values = metrics_override
        else:
            creds = json.loads(CredentialCipher().decrypt(account.encrypted_credentials))
            access_token = creds.get("access_token", "")
            if not access_token:
                return {
                    name: {"value": None, "data_status": "PERMISSION_DENIED"}
                    for name, _, _ in INSTAGRAM_METRICS_CATALOG
                }
            try:
                async with httpx.AsyncClient(timeout=20.0) as client:
                    resp = await client.get(
                        f"https://graph.facebook.com/v21.0/{platform_content_id}/insights",
                        params={
                            "metric": "plays,reach,likes,comments,shares,saved,ig_reels_avg_watch_time",
                            "access_token": access_token,
                        },
                    )
                if resp.status_code in (401, 403):
                    return {
                        name: {"value": None, "data_status": "PERMISSION_DENIED"}
                        for name, _, _ in INSTAGRAM_METRICS_CATALOG
                    }
                if resp.status_code == 429:
                    return {
                        name: {"value": None, "data_status": "RATE_LIMITED"}
                        for name, _, _ in INSTAGRAM_METRICS_CATALOG
                    }
                resp.raise_for_status()
                for item in resp.json().get("data", []):
                    key = (
                        "saves"
                        if item["name"] == "saved"
                        else (
                            "ig_reels_avg_watch_time_sec"
                            if item["name"] == "ig_reels_avg_watch_time"
                            else item["name"]
                        )
                    )
                    vals = item.get("values") or []
                    if vals:
                        val = vals[0].get("value")
                        raw_values[key] = (
                            (val / 1000.0) if key == "ig_reels_avg_watch_time_sec" and val else val
                        )
            except Exception:
                return {
                    name: {"value": None, "data_status": "SOURCE_ERROR"}
                    for name, _, _ in INSTAGRAM_METRICS_CATALOG
                }

        normalized: dict[str, dict[str, Any]] = {}
        for metric_name, _, _ in INSTAGRAM_METRICS_CATALOG:
            if metric_name not in raw_values or raw_values[metric_name] is None:
                normalized[metric_name] = {"value": None, "data_status": "UNAVAILABLE"}
            else:
                normalized[metric_name] = {
                    "value": float(raw_values[metric_name]),
                    "data_status": "AVAILABLE",
                }
        return normalized
