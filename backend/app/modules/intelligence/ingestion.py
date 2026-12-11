"""Source Registry management and external content ingestion pipeline."""

from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from typing import Any
from uuid import UUID
from xml.etree import ElementTree

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.modules.intelligence.models import (
    ExternalContentItem,
    IntelligenceSource,
    SourceFetchRun,
)
from app.modules.intelligence.sanitizer import (
    canonicalize_url,
    compute_content_hash,
    sanitize_external_text,
    token_jaccard_similarity,
)

SUPPORTED_ACCESS_METHODS = {
    "official_api",
    "rss_feed",
    "public_webpage",
    "user_provided",
    "third_party_provider",
}


def _as_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt


def _parse_pub_date(raw: str | datetime | None) -> datetime | None:
    if raw is None:
        return None
    if isinstance(raw, datetime):
        return _as_utc(raw)
    try:
        return _as_utc(datetime.fromisoformat(raw.replace("Z", "+00:00")))
    except ValueError:
        pass
    try:
        return _as_utc(parsedate_to_datetime(raw))
    except Exception:
        return None


async def create_intelligence_source(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    channel_id: UUID | None,
    name: str,
    source_type: str,
    source_url: str,
    access_method: str,
    niche: str = "",
    reliability_score: float = 0.7,
    monitoring_interval_minutes: int = 360,
    permission_notes: str = "",
) -> IntelligenceSource:
    if access_method not in SUPPORTED_ACCESS_METHODS:
        raise AppError("UNSUPPORTED_ACCESS_METHOD", f"Unsupported access method '{access_method}'.")
    clean_url = canonicalize_url(source_url)
    source = IntelligenceSource(
        workspace_id=workspace_id,
        channel_id=channel_id,
        name=name,
        source_type=source_type,
        source_url=clean_url,
        access_method=access_method,
        niche=niche,
        reliability_score=reliability_score,
        monitoring_interval_minutes=monitoring_interval_minutes,
        permission_notes=permission_notes,
        status="ACTIVE",
    )
    db.add(source)
    await db.commit()
    await db.refresh(source)
    return source


async def list_intelligence_sources(db: AsyncSession, workspace_id: UUID) -> list[IntelligenceSource]:
    return list(
        (
            await db.scalars(
                select(IntelligenceSource)
                .where(IntelligenceSource.workspace_id == workspace_id)
                .order_by(IntelligenceSource.created_at.desc())
            )
        ).all()
    )


async def _fetch_rss_feed(url: str) -> list[dict[str, Any]]:
    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
        resp = await client.get(
            url, headers={"User-Agent": "Mozilla/5.0 (compatible; AutonomousMediaStudio/1.0)"}
        )
        resp.raise_for_status()
    root = ElementTree.fromstring(resp.text)
    items: list[dict[str, Any]] = []
    for item in root.findall("./channel/item")[:25]:
        items.append(
            {
                "external_id": (item.findtext("guid") or item.findtext("link") or "").strip() or None,
                "url": (item.findtext("link") or url).strip(),
                "title": (item.findtext("title") or "Untitled").strip(),
                "published_at": item.findtext("pubDate"),
                "text": item.findtext("description") or "",
            }
        )
    return items


async def run_source_fetch(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    source_id: UUID,
    items_override: list[dict[str, Any]] | None = None,
    simulate_failure: str | None = None,
    stale_after_days: int = 180,
) -> tuple[SourceFetchRun, list[ExternalContentItem]]:
    """Execute a source ingestion run with deduplication, staleness check, and backoff."""
    source = await db.scalar(
        select(IntelligenceSource).where(
            IntelligenceSource.id == source_id,
            IntelligenceSource.workspace_id == workspace_id,
        )
    )
    if not source:
        raise AppError("SOURCE_NOT_FOUND", "Intelligence source not found.", status_code=404)
    if source.status in {"DISABLED", "ARCHIVED"}:
        raise AppError("SOURCE_INACTIVE", f"Source is '{source.status}'.", status_code=409)

    now = datetime.now(UTC)
    if source.suspended_until and _as_utc(source.suspended_until) > now:
        raise AppError("SOURCE_SUSPENDED", "Source is temporarily suspended after failures.", status_code=429)

    fetch_run = SourceFetchRun(source_id=source.id, started_at=now, status="RUNNING")
    db.add(fetch_run)
    await db.flush()

    try:
        if simulate_failure:
            raise RuntimeError(simulate_failure)

        if items_override is not None:
            raw_items = items_override
        elif source.access_method == "rss_feed":
            raw_items = await _fetch_rss_feed(source.source_url)
        else:
            raw_items = []

        fetch_run.items_fetched = len(raw_items)
        existing_items = (
            await db.scalars(select(ExternalContentItem).where(ExternalContentItem.source_id == source.id))
        ).all()

        existing_ext_ids = {i.external_id for i in existing_items if i.external_id}
        existing_urls = {i.canonical_url for i in existing_items}
        existing_hashes = {i.content_hash for i in existing_items}

        created_items: list[ExternalContentItem] = []
        for raw in raw_items:
            ext_id = raw.get("external_id")
            canon_url = canonicalize_url(raw.get("url") or source.source_url)
            title = sanitize_external_text(raw.get("title") or "Untitled")[:500]
            body = sanitize_external_text(raw.get("text") or title)
            content_hash = compute_content_hash(title, body)

            # Levels 1-3: Exact duplicate elimination
            if ext_id and ext_id in existing_ext_ids:
                continue
            if canon_url in existing_urls:
                continue
            if content_hash in existing_hashes:
                continue

            # Level 4: Near-duplicate check
            near_dup_id = None
            for prev in existing_items:
                if token_jaccard_similarity(f"{title} {body}", f"{prev.title} {prev.sanitized_text}") >= 0.85:
                    near_dup_id = prev.id
                    break

            pub_dt = _parse_pub_date(raw.get("published_at"))
            is_outdated = bool(pub_dt and pub_dt < (now - timedelta(days=stale_after_days)))

            item = ExternalContentItem(
                source_id=source.id,
                source_fetch_run_id=fetch_run.id,
                external_id=ext_id,
                canonical_url=canon_url,
                title=title,
                published_at=pub_dt,
                fetched_at=now,
                language=raw.get("language", "en"),
                content_hash=content_hash,
                sanitized_text=body,
                is_outdated=is_outdated,
                near_duplicate_of_id=near_dup_id,
                metadata_json=raw.get("metadata", {}),
            )
            db.add(item)
            created_items.append(item)
            existing_items.append(item)
            if ext_id:
                existing_ext_ids.add(ext_id)
            existing_urls.add(canon_url)
            existing_hashes.add(content_hash)

        fetch_run.items_processed = len(created_items)
        fetch_run.status = "SUCCEEDED"
        fetch_run.completed_at = datetime.now(UTC)

        source.last_fetched_at = fetch_run.completed_at
        source.failure_count = 0
        source.suspended_until = None
        source.status = "ACTIVE"

        await db.commit()
        for item in created_items:
            await db.refresh(item)
        await db.refresh(fetch_run)
        return fetch_run, created_items

    except Exception as exc:
        fetch_run.status = "FAILED"
        fetch_run.error_code = type(exc).__name__
        fetch_run.error_message = str(exc)[:500]
        fetch_run.completed_at = datetime.now(UTC)

        source.failure_count += 1
        source.last_failed_at = fetch_run.completed_at
        if source.failure_count >= 3:
            backoff_min = min(360, 5 * (3 ** (source.failure_count - 3)))
            source.suspended_until = fetch_run.completed_at + timedelta(minutes=backoff_min)
            source.status = "SUSPENDED"

        await db.commit()
        await db.refresh(fetch_run)
        return fetch_run, []
