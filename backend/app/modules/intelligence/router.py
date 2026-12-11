"""Intelligence sources, fetch runs, competitors, and knowledge API routes."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import WorkspaceContext, require_role
from app.core.database import get_db
from app.core.exceptions import AppError
from app.core.permissions import WorkspaceRole
from app.core.responses import success_response
from app.modules.intelligence.competitors import (
    analyze_competitor_public_videos,
    list_competitors,
    register_competitor,
)
from app.modules.intelligence.ingestion import (
    create_intelligence_source,
    list_intelligence_sources,
    run_source_fetch,
)
from app.modules.intelligence.knowledge import (
    extract_knowledge_from_item,
    get_knowledge_item,
    list_knowledge_items,
    review_knowledge_item,
)
from app.modules.intelligence.models import IntelligenceSource, KnowledgeItem, SourceFetchRun
from app.modules.intelligence.schemas import (
    CompetitorAnalyseRequest,
    CompetitorCreateRequest,
    KnowledgeReviewRequest,
    SourceCreateRequest,
    SourceFetchRequest,
    SourceOut,
    SourceUpdateRequest,
)

intelligence_router = APIRouter(prefix="/intelligence", tags=["External Intelligence"])
knowledge_router = APIRouter(prefix="/knowledge", tags=["Knowledge Base"])


def _source_to_out(src: IntelligenceSource) -> dict:
    return SourceOut(
        id=src.id,
        workspace_id=src.workspace_id,
        channel_id=src.channel_id,
        name=src.name,
        source_type=src.source_type,
        source_url=src.source_url,
        access_method=src.access_method,
        niche=src.niche,
        reliability_score=src.reliability_score,
        monitoring_interval_minutes=src.monitoring_interval_minutes,
        failure_count=src.failure_count,
        status=src.status,
        last_fetched_at=src.last_fetched_at,
        created_at=src.created_at,
    ).model_dump(mode="json")


def _knowledge_to_dict(k: KnowledgeItem) -> dict:
    return {
        "id": str(k.id),
        "workspace_id": str(k.workspace_id),
        "scope_channel_id": str(k.scope_channel_id) if k.scope_channel_id else None,
        "category": k.category,
        "claim_text": k.claim_text,
        "knowledge_type": k.knowledge_type,
        "confidence": k.confidence,
        "verification_status": k.verification_status,
        "relevance_score": k.relevance_score,
        "contradiction_refs": k.contradiction_refs,
        "created_at": k.created_at.isoformat(),
        "evidences": [
            {
                "id": str(e.id),
                "external_content_item_id": (
                    str(e.external_content_item_id) if e.external_content_item_id else None
                ),
                "evidence_type": e.evidence_type,
                "relevance": e.relevance,
                "note": e.note,
            }
            for e in k.evidences
        ],
    }


@intelligence_router.get("/sources")
async def get_sources(
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.VIEWER)),
    db: AsyncSession = Depends(get_db),
):
    rows = await list_intelligence_sources(db, ctx.workspace_id)
    return success_response([_source_to_out(r) for r in rows])


@intelligence_router.post("/sources", status_code=status.HTTP_201_CREATED)
async def post_source(
    payload: SourceCreateRequest,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.EDITOR)),
    db: AsyncSession = Depends(get_db),
):
    src = await create_intelligence_source(
        db,
        workspace_id=ctx.workspace_id,
        channel_id=payload.channel_id,
        name=payload.name,
        source_type=payload.source_type,
        source_url=payload.source_url,
        access_method=payload.access_method,
        niche=payload.niche,
        reliability_score=payload.reliability_score,
        monitoring_interval_minutes=payload.monitoring_interval_minutes,
        permission_notes=payload.permission_notes,
    )
    return success_response(_source_to_out(src))


@intelligence_router.patch("/sources/{source_id}")
async def patch_source(
    source_id: UUID,
    payload: SourceUpdateRequest,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.EDITOR)),
    db: AsyncSession = Depends(get_db),
):
    src = await db.scalar(
        select(IntelligenceSource).where(
            IntelligenceSource.id == source_id,
            IntelligenceSource.workspace_id == ctx.workspace_id,
        )
    )
    if not src:
        raise AppError("SOURCE_NOT_FOUND", "Intelligence source not found.", status_code=404)
    if payload.status is not None:
        src.status = payload.status
    if payload.reliability_score is not None:
        src.reliability_score = payload.reliability_score
    if payload.monitoring_interval_minutes is not None:
        src.monitoring_interval_minutes = payload.monitoring_interval_minutes
    await db.commit()
    await db.refresh(src)
    return success_response(_source_to_out(src))


@intelligence_router.post("/sources/{source_id}/fetch")
async def post_fetch_source(
    source_id: UUID,
    payload: SourceFetchRequest | None = None,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.EDITOR)),
    db: AsyncSession = Depends(get_db),
):
    req = payload or SourceFetchRequest()
    fetch_run, created_items = await run_source_fetch(
        db,
        workspace_id=ctx.workspace_id,
        source_id=source_id,
        items_override=req.items,
    )
    extracted_ids: list[str] = []
    if req.auto_extract:
        for item in created_items:
            k_item = await extract_knowledge_from_item(
                db,
                workspace_id=ctx.workspace_id,
                content_item_id=item.id,
                category=req.category,
            )
            extracted_ids.append(str(k_item.id))

    return success_response(
        {
            "fetch_run_id": str(fetch_run.id),
            "status": fetch_run.status,
            "items_fetched": fetch_run.items_fetched,
            "items_processed": fetch_run.items_processed,
            "extracted_knowledge_ids": extracted_ids,
        }
    )


@intelligence_router.get("/sources/{source_id}/runs")
async def get_source_runs(
    source_id: UUID,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.VIEWER)),
    db: AsyncSession = Depends(get_db),
):
    src = await db.scalar(
        select(IntelligenceSource).where(
            IntelligenceSource.id == source_id,
            IntelligenceSource.workspace_id == ctx.workspace_id,
        )
    )
    if not src:
        raise AppError("SOURCE_NOT_FOUND", "Intelligence source not found.", status_code=404)
    runs = (
        await db.scalars(
            select(SourceFetchRun)
            .where(SourceFetchRun.source_id == source_id)
            .order_by(SourceFetchRun.started_at.desc())
            .limit(20)
        )
    ).all()
    return success_response(
        [
            {
                "id": str(r.id),
                "status": r.status,
                "items_fetched": r.items_fetched,
                "items_processed": r.items_processed,
                "error_code": r.error_code,
                "started_at": r.started_at.isoformat(),
                "completed_at": r.completed_at.isoformat() if r.completed_at else None,
            }
            for r in runs
        ]
    )


@intelligence_router.get("/competitors")
async def get_competitors(
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.VIEWER)),
    db: AsyncSession = Depends(get_db),
):
    rows = await list_competitors(db, ctx.workspace_id)
    return success_response(
        [
            {
                "id": str(c.id),
                "channel_id": str(c.channel_id),
                "platform": c.platform,
                "creator_identifier": c.creator_identifier,
                "display_name": c.display_name,
                "status": c.status,
            }
            for c in rows
        ]
    )


@intelligence_router.post("/competitors", status_code=status.HTTP_201_CREATED)
async def post_competitor(
    payload: CompetitorCreateRequest,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.EDITOR)),
    db: AsyncSession = Depends(get_db),
):
    comp = await register_competitor(
        db,
        workspace_id=ctx.workspace_id,
        channel_id=payload.channel_id,
        platform=payload.platform,
        creator_identifier=payload.creator_identifier,
        display_name=payload.display_name,
    )
    return success_response(
        {
            "id": str(comp.id),
            "channel_id": str(comp.channel_id),
            "platform": comp.platform,
            "creator_identifier": comp.creator_identifier,
            "display_name": comp.display_name,
            "status": comp.status,
        }
    )


@intelligence_router.post("/competitors/{competitor_id}/analyse", status_code=status.HTTP_201_CREATED)
async def post_analyse_competitor(
    competitor_id: UUID,
    payload: CompetitorAnalyseRequest,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.EDITOR)),
    db: AsyncSession = Depends(get_db),
):
    obs = await analyze_competitor_public_videos(
        db,
        workspace_id=ctx.workspace_id,
        competitor_id=competitor_id,
        public_videos=payload.public_videos,
        observation_period=payload.observation_period,
    )
    return success_response(
        {
            "id": str(obs.id),
            "competitor_source_id": str(obs.competitor_source_id),
            "observation_period": obs.observation_period,
            "patterns": obs.patterns,
            "data_availability": obs.data_availability,
            "sources": obs.sources,
        }
    )


@knowledge_router.get("")
async def get_knowledge_list(
    channel_id: UUID | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    include_outdated: bool = Query(default=False),
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.VIEWER)),
    db: AsyncSession = Depends(get_db),
):
    rows = await list_knowledge_items(
        db,
        workspace_id=ctx.workspace_id,
        channel_id=channel_id,
        status_filter=status_filter,
        include_outdated=include_outdated,
    )
    return success_response([_knowledge_to_dict(k) for k in rows])


@knowledge_router.get("/{knowledge_id}")
async def get_knowledge_detail(
    knowledge_id: UUID,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.VIEWER)),
    db: AsyncSession = Depends(get_db),
):
    item = await get_knowledge_item(db, ctx.workspace_id, knowledge_id)
    return success_response(_knowledge_to_dict(item))


@knowledge_router.post("/{knowledge_id}/review")
async def post_review_knowledge(
    knowledge_id: UUID,
    payload: KnowledgeReviewRequest,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.REVIEWER)),
    db: AsyncSession = Depends(get_db),
):
    item = await review_knowledge_item(
        db,
        workspace_id=ctx.workspace_id,
        knowledge_id=knowledge_id,
        target_status=payload.verification_status,
        note=payload.note,
    )
    return success_response(_knowledge_to_dict(item))
