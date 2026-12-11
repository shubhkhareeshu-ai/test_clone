"""Cross-platform analytics ingestion, comparable groups, and evidence-based diagnosis."""

from statistics import median
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.integrations.instagram.analytics import INSTAGRAM_METRICS_CATALOG, InstagramInsightsAdapter
from app.integrations.youtube.analytics import YOUTUBE_METRICS_CATALOG, YouTubeAnalyticsAdapter
from app.modules.analytics.models import AnalyticsSnapshot, DiagnosisReport, MetricDefinition
from app.modules.channels.models import ConnectedAccount
from app.modules.content.models import ContentJob
from app.modules.publishing.models import PublishingRecord

VALID_PERIODS = {"1h", "6h", "24h", "72h", "7d", "30d"}


async def ensure_metric_definitions(db: AsyncSession) -> dict[tuple[str, str], MetricDefinition]:
    existing = list((await db.scalars(select(MetricDefinition))).all())
    by_key = {(m.platform, m.metric_name): m for m in existing}

    added = False
    for platform, catalog in [
        ("youtube", YOUTUBE_METRICS_CATALOG),
        ("instagram", INSTAGRAM_METRICS_CATALOG),
    ]:
        for name, unit, desc in catalog:
            if (platform, name) not in by_key:
                m = MetricDefinition(
                    platform=platform,
                    metric_name=name,
                    definition_version="v1",
                    unit=unit,
                    description=desc,
                )
                db.add(m)
                by_key[(platform, name)] = m
                added = True
    if added:
        await db.commit()
        for m in by_key.values():
            await db.refresh(m)
    return by_key


async def sync_publishing_analytics(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    publishing_id: UUID,
    measurement_period: str = "24h",
    metrics_override: dict[str, Any] | None = None,
) -> list[AnalyticsSnapshot]:
    if measurement_period not in VALID_PERIODS:
        raise AppError("INVALID_PERIOD", f"Unsupported measurement period '{measurement_period}'.")

    pub = await db.scalar(
        select(PublishingRecord).where(
            PublishingRecord.id == publishing_id,
            PublishingRecord.workspace_id == workspace_id,
        )
    )
    if not pub:
        raise AppError("PUBLISHING_RECORD_NOT_FOUND", "Publishing record not found.", status_code=404)
    if pub.status != "PUBLISHED" or not pub.platform_content_id:
        raise AppError(
            "CONTENT_NOT_PUBLISHED", "Analytics can only sync for published posts.", status_code=409
        )

    account = await db.scalar(select(ConnectedAccount).where(ConnectedAccount.id == pub.connected_account_id))
    job = await db.scalar(select(ContentJob).where(ContentJob.id == pub.content_job_id))
    if not account or not job:
        raise AppError("LINKED_RESOURCE_MISSING", "Connected account or job not found.", status_code=404)

    defs_by_key = await ensure_metric_definitions(db)
    if pub.platform == "youtube":
        raw_metrics = await YouTubeAnalyticsAdapter().fetch_metrics(
            account=account,
            platform_content_id=pub.platform_content_id,
            metrics_override=metrics_override,
        )
    elif pub.platform == "instagram":
        raw_metrics = await InstagramInsightsAdapter().fetch_metrics(
            account=account,
            platform_content_id=pub.platform_content_id,
            metrics_override=metrics_override,
        )
    else:
        raise AppError("UNSUPPORTED_PLATFORM", f"Unsupported analytics platform '{pub.platform}'.")

    created: list[AnalyticsSnapshot] = []
    for metric_name, obs in raw_metrics.items():
        m_def = defs_by_key.get((pub.platform, metric_name))
        if not m_def:
            continue
        status = obs["data_status"]
        # Strictly preserve None when data is not AVAILABLE (never coerce missing to 0).
        val = obs["value"] if status == "AVAILABLE" else None
        snap = AnalyticsSnapshot(
            workspace_id=workspace_id,
            channel_id=job.channel_id,
            content_job_id=job.id,
            publishing_record_id=pub.id,
            metric_definition_id=m_def.id,
            metric_value=val,
            measurement_period=measurement_period,
            data_status=status,
            source_payload={"platform": pub.platform, "raw": obs},
        )
        db.add(snap)
        created.append(snap)

    await db.commit()
    for s in created:
        await db.refresh(s)
    return created


async def get_job_metrics_map(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    content_job_id: UUID,
    platform: str,
    measurement_period: str = "24h",
) -> dict[str, dict[str, Any]]:
    defs = await ensure_metric_definitions(db)
    def_by_id = {d.id: d for d in defs.values()}

    rows = (
        await db.scalars(
            select(AnalyticsSnapshot)
            .join(MetricDefinition, MetricDefinition.id == AnalyticsSnapshot.metric_definition_id)
            .where(
                AnalyticsSnapshot.workspace_id == workspace_id,
                AnalyticsSnapshot.content_job_id == content_job_id,
                AnalyticsSnapshot.measurement_period == measurement_period,
                MetricDefinition.platform == platform,
            )
            .order_by(AnalyticsSnapshot.observed_at.asc())
        )
    ).all()

    out: dict[str, dict[str, Any]] = {}
    for row in rows:
        m_def = def_by_id[row.metric_definition_id]
        out[m_def.metric_name] = {
            "value": row.metric_value,
            "unit": m_def.unit,
            "data_status": row.data_status,
            "definition_version": m_def.definition_version,
            "platform": m_def.platform,
        }
    return out


async def compute_comparison_group(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    content_job_id: UUID,
    platform: str,
    measurement_period: str = "24h",
) -> dict[str, Any]:
    """Compare a job strictly against peers with matching channel, platform, format, and age."""
    job = await db.scalar(
        select(ContentJob).where(
            ContentJob.id == content_job_id,
            ContentJob.workspace_id == workspace_id,
        )
    )
    if not job:
        raise AppError("CONTENT_JOB_NOT_FOUND", "Content job not found.", status_code=404)

    peer_jobs = list(
        (
            await db.scalars(
                select(ContentJob).where(
                    ContentJob.workspace_id == workspace_id,
                    ContentJob.channel_id == job.channel_id,
                    ContentJob.stream_type == job.stream_type,
                    ContentJob.id != job.id,
                )
            )
        ).all()
    )
    peer_ids = [p.id for p in peer_jobs]

    defs = await ensure_metric_definitions(db)
    def_by_id = {d.id: d for d in defs.values()}

    metric_buckets: dict[str, list[float]] = {}
    peers_with_data: set[UUID] = set()
    if peer_ids:
        snaps = (
            await db.scalars(
                select(AnalyticsSnapshot)
                .join(MetricDefinition, MetricDefinition.id == AnalyticsSnapshot.metric_definition_id)
                .where(
                    AnalyticsSnapshot.content_job_id.in_(peer_ids),
                    AnalyticsSnapshot.measurement_period == measurement_period,
                    AnalyticsSnapshot.data_status == "AVAILABLE",
                    AnalyticsSnapshot.metric_value.is_not(None),
                    MetricDefinition.platform == platform,
                )
            )
        ).all()
        for snap in snaps:
            peers_with_data.add(snap.content_job_id)
            m_name = def_by_id[snap.metric_definition_id].metric_name
            if snap.metric_value is not None:
                metric_buckets.setdefault(m_name, []).append(snap.metric_value)

    peer_count = len(peers_with_data)
    if peer_count >= 3:
        comparability = "HIGH COMPARABILITY"
    elif peer_count >= 1:
        comparability = "PARTIAL COMPARABILITY"
    else:
        comparability = "LOW COMPARABILITY"

    medians = {k: round(float(median(vals)), 2) for k, vals in metric_buckets.items() if vals}
    return {
        "platform": platform,
        "stream_type": job.stream_type,
        "measurement_period": measurement_period,
        "peer_count": peer_count,
        "comparability_level": comparability,
        "group_medians": medians,
    }


async def diagnose_content_performance(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    content_job_id: UUID,
    platform: str = "youtube",
    measurement_period: str = "24h",
) -> DiagnosisReport:
    """Generate an evidence-backed diagnosis preserving uncertainty and alternatives."""
    job = await db.scalar(
        select(ContentJob).where(
            ContentJob.id == content_job_id,
            ContentJob.workspace_id == workspace_id,
        )
    )
    if not job:
        raise AppError("CONTENT_JOB_NOT_FOUND", "Content job not found.", status_code=404)

    metrics = await get_job_metrics_map(
        db,
        workspace_id=workspace_id,
        content_job_id=job.id,
        platform=platform,
        measurement_period=measurement_period,
    )
    comp = await compute_comparison_group(
        db,
        workspace_id=workspace_id,
        content_job_id=job.id,
        platform=platform,
        measurement_period=measurement_period,
    )
    medians = comp["group_medians"]
    comparability = comp["comparability_level"]
    confidence = "moderate" if comparability == "HIGH COMPARABILITY" else "low"

    problem = "healthy_or_insufficient_signal"
    evidence: list[str] = []
    possible: list[str] = []
    alternatives: list[str] = ["Audience timing variance", "Topic seasonality or external news cycle"]
    next_action = "Continue monitoring through next snapshot window."
    exp_required = False

    if platform == "youtube":
        imp = (metrics.get("impressions") or {}).get("value")
        ctr = (metrics.get("impressions_ctr") or {}).get("value")
        apv = (metrics.get("average_percentage_viewed") or {}).get("value")

        med_imp = medians.get("impressions")
        med_ctr = medians.get("impressions_ctr")
        med_apv = medians.get("average_percentage_viewed")

        # PRD 5.6 rule: Low impressions alone does NOT prove thumbnail failure.
        if imp is not None and imp < 100 and (med_imp is None or imp < med_imp * 0.5):
            problem = "low_initial_distribution"
            evidence.append(f"impressions={imp} (below distribution threshold; CTR alone inconclusive)")
            possible.append("Topic search/browse demand or early indexing delay")
            alternatives.append("Channel metadata alignment or publishing time window")
            next_action = "Evaluate topic demand and publishing window; avoid blaming thumbnail prematurely."
            exp_required = True
        elif (
            imp is not None
            and imp >= 100
            and ctr is not None
            and ((med_ctr is not None and ctr < med_ctr * 0.75) or ctr < 3.0)
        ):
            problem = "low_packaging_ctr"
            evidence.append(f"impressions={imp}, impressions_ctr={ctr}% vs median={med_ctr}")
            possible.append("Title curiosity gap or thumbnail contrast may underperform peers")
            alternatives.append("Broader non-core audience test impressions lowering CTR")
            next_action = "Run a controlled title/thumbnail packaging experiment."
            exp_required = True
        elif apv is not None and ((med_apv is not None and apv < med_apv * 0.75) or apv < 30.0):
            problem = "low_early_retention"
            evidence.append(f"average_percentage_viewed={apv}% vs median={med_apv}")
            possible.append("Opening hook or early scene pacing may not match viewer expectation")
            alternatives.append("Topic complexity mismatch with click promise")
            next_action = "Run an opening-hook and 1.5-2.5s cut-pacing experiment."
            exp_required = True

    elif platform == "instagram":
        reach = (metrics.get("reach") or {}).get("value")
        saves = (metrics.get("saves") or {}).get("value")
        watch = (metrics.get("ig_reels_avg_watch_time_sec") or {}).get("value")
        med_reach = medians.get("reach")
        med_watch = medians.get("ig_reels_avg_watch_time_sec")

        if reach is not None and med_reach and reach < med_reach * 0.6:
            problem = "low_reels_reach"
            evidence.append(f"reach={reach} vs peer median={med_reach}")
            possible.append("Initial 2-second hook retention or shareability may be below baseline")
            next_action = "Test tighter 9:16 visual hook and share-worthy CTA."
            exp_required = True
        elif watch is not None and med_watch and watch < med_watch * 0.75:
            problem = "low_reels_watch_time"
            evidence.append(f"ig_reels_avg_watch_time_sec={watch} vs median={med_watch}, saves={saves}")
            possible.append("Mid-reel pacing drop or unclear loop payoff")
            next_action = "Experiment with faster mid-reel pattern interrupts."
            exp_required = True

    report = DiagnosisReport(
        workspace_id=workspace_id,
        channel_id=job.channel_id,
        content_job_id=job.id,
        problem=problem,
        relevant_metrics=metrics,
        comparison_group_summary=comp,
        comparability_level=comparability,
        supporting_evidence=evidence,
        possible_explanations=possible,
        alternative_explanations=alternatives,
        confidence=confidence,
        recommended_next_action=next_action,
        experiment_required=exp_required,
    )
    db.add(report)
    await db.commit()
    await db.refresh(report)
    return report


async def get_analytics_overview(db: AsyncSession, workspace_id: UUID) -> dict[str, Any]:
    """Cross-platform summary keeping YouTube and Instagram definitions separate + Derived-Short funnel."""
    pubs = list(
        (
            await db.scalars(
                select(PublishingRecord).where(
                    PublishingRecord.workspace_id == workspace_id,
                    PublishingRecord.status == "PUBLISHED",
                )
            )
        ).all()
    )
    defs = await ensure_metric_definitions(db)
    def_by_id = {d.id: d for d in defs.values()}
    snaps = list(
        (
            await db.scalars(
                select(AnalyticsSnapshot).where(
                    AnalyticsSnapshot.workspace_id == workspace_id,
                    AnalyticsSnapshot.data_status == "AVAILABLE",
                    AnalyticsSnapshot.metric_value.is_not(None),
                )
            )
        ).all()
    )

    yt_totals: dict[str, float] = {}
    ig_totals: dict[str, float] = {}
    for snap in snaps:
        m_def = def_by_id.get(snap.metric_definition_id)
        if not m_def or snap.metric_value is None:
            continue
        if m_def.platform == "youtube" and m_def.metric_name in {
            "views",
            "likes",
            "watch_time_minutes",
            "subscribers_gained",
        }:
            yt_totals[m_def.metric_name] = yt_totals.get(m_def.metric_name, 0.0) + snap.metric_value
        elif m_def.platform == "instagram" and m_def.metric_name in {"plays", "reach", "likes", "saves"}:
            ig_totals[m_def.metric_name] = ig_totals.get(m_def.metric_name, 0.0) + snap.metric_value

    jobs = list((await db.scalars(select(ContentJob).where(ContentJob.workspace_id == workspace_id))).all())
    longform_count = sum(1 for j in jobs if j.stream_type == "longform_5m")
    derived_count = sum(1 for j in jobs if j.stream_type == "derived_short")
    standalone_count = sum(1 for j in jobs if j.stream_type == "standalone_short")

    return {
        "published_count": len(pubs),
        "youtube": {"totals": yt_totals, "published": sum(1 for p in pubs if p.platform == "youtube")},
        "instagram": {"totals": ig_totals, "published": sum(1 for p in pubs if p.platform == "instagram")},
        "content_streams": {
            "longform_5m": longform_count,
            "derived_short": derived_count,
            "standalone_short": standalone_count,
        },
    }
