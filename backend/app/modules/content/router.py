"""Content Jobs, Custom Concept Briefs, Research Dossiers, and Scripts API routes."""

from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import WorkspaceContext, require_role
from app.core.database import get_db
from app.core.permissions import WorkspaceRole
from app.core.responses import success_response
from app.modules.content.models import ContentJob, ScriptVersion
from app.modules.content.script_service import (
    ensure_storytelling_techniques,
    generate_script_version,
    list_script_versions,
)
from app.modules.content.service import (
    create_content_job_from_concept,
    create_content_job_from_opportunity,
    get_content_job,
    list_content_jobs,
)
from app.modules.research.models import ResearchDossier
from app.modules.research.service import build_research_dossier, get_latest_dossier_for_job

router = APIRouter(prefix="/content", tags=["Content & Creative"])


class CreateFromOpportunityRequest(BaseModel):
    opportunity_id: UUID
    stream_type: Literal["longform_5m", "standalone_short"] | None = None


class CreateFromConceptRequest(BaseModel):
    channel_id: UUID
    concept_prompt: str = Field(min_length=5, max_length=4000)
    title: str | None = Field(default=None, max_length=300)
    stream_type: Literal["longform_5m", "standalone_short"] = "longform_5m"


class GenerateResearchRequest(BaseModel):
    claims_override: list[dict[str, Any]] | None = None
    reference_urls: list[str] = Field(default_factory=list)


class GenerateScriptRequest(BaseModel):
    storytelling_pattern: str = "curiosity-gap"
    generate_alternative_hooks: bool = True
    script_override_text: str | None = None


def _job_to_dict(j: ContentJob) -> dict:
    return {
        "id": str(j.id),
        "channel_id": str(j.channel_id),
        "opportunity_id": str(j.opportunity_id) if j.opportunity_id else None,
        "parent_job_id": str(j.parent_job_id) if j.parent_job_id else None,
        "brand_dna_version_id": str(j.brand_dna_version_id),
        "strategy_version_id": str(j.strategy_version_id),
        "stream_type": j.stream_type,
        "input_mode": j.input_mode,
        "user_concept_prompt": j.user_concept_prompt,
        "title": j.title,
        "format": j.format,
        "target_duration_sec": j.target_duration_sec,
        "status": j.status,
        "created_at": j.created_at.isoformat(),
    }


def _dossier_to_dict(d: ResearchDossier) -> dict:
    return {
        "id": str(d.id),
        "content_job_id": str(d.content_job_id),
        "version_number": d.version_number,
        "research_question": d.research_question,
        "topic_background": d.topic_background,
        "research_summary": d.research_summary,
        "knowledge_gaps": d.knowledge_gaps,
        "confidence": d.confidence,
        "requires_human_review": d.requires_human_review,
        "status": d.status,
        "claims": [
            {
                "id": str(c.id),
                "claim_text": c.claim_text,
                "claim_type": c.claim_type,
                "verification_status": c.verification_status,
                "confidence": c.confidence,
                "sources": [
                    {
                        "source_url": s.source_url,
                        "source_title": s.source_title,
                        "evidence_note": s.evidence_note,
                    }
                    for s in c.sources
                ],
            }
            for c in d.claims
        ],
    }


def _script_to_dict(s: ScriptVersion) -> dict:
    return {
        "id": str(s.id),
        "content_job_id": str(s.content_job_id),
        "research_dossier_id": str(s.research_dossier_id) if s.research_dossier_id else None,
        "version_number": s.version_number,
        "storytelling_pattern": s.storytelling_pattern,
        "hook": s.hook,
        "alternative_hooks": s.alternative_hooks,
        "script_content": s.script_content,
        "claim_refs": s.claim_refs,
        "originality_score": s.originality_score,
        "originality_passed": s.originality_passed,
        "status": s.status,
        "created_at": s.created_at.isoformat(),
    }


@router.get("")
async def get_jobs(
    channel_id: UUID | None = Query(default=None),
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.VIEWER)),
    db: AsyncSession = Depends(get_db),
):
    rows = await list_content_jobs(db, ctx.workspace_id, channel_id=channel_id)
    return success_response([_job_to_dict(j) for j in rows])


@router.post("", status_code=status.HTTP_201_CREATED)
async def post_job_from_opportunity(
    payload: CreateFromOpportunityRequest,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.EDITOR)),
    db: AsyncSession = Depends(get_db),
):
    job = await create_content_job_from_opportunity(
        db,
        workspace_id=ctx.workspace_id,
        opportunity_id=payload.opportunity_id,
        stream_type=payload.stream_type,
    )
    return success_response(_job_to_dict(job))


@router.post("/from-concept", status_code=status.HTTP_201_CREATED)
async def post_job_from_concept(
    payload: CreateFromConceptRequest,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.EDITOR)),
    db: AsyncSession = Depends(get_db),
):
    job = await create_content_job_from_concept(
        db,
        workspace_id=ctx.workspace_id,
        channel_id=payload.channel_id,
        concept_prompt=payload.concept_prompt,
        title=payload.title,
        stream_type=payload.stream_type,
    )
    return success_response(_job_to_dict(job))


@router.get("/storytelling-techniques")
async def get_storytelling_techniques(
    _: WorkspaceContext = Depends(require_role(WorkspaceRole.VIEWER)),
    db: AsyncSession = Depends(get_db),
):
    rows = await ensure_storytelling_techniques(db)
    return success_response(
        [
            {
                "id": str(t.id),
                "name": t.name,
                "pattern_type": t.pattern_type,
                "description": t.description,
                "structure_template": t.structure_template,
            }
            for t in rows
        ]
    )


@router.get("/{content_id}")
async def get_job_detail(
    content_id: UUID,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.VIEWER)),
    db: AsyncSession = Depends(get_db),
):
    job = await get_content_job(db, ctx.workspace_id, content_id)
    return success_response(_job_to_dict(job))


@router.post("/{content_id}/research", status_code=status.HTTP_201_CREATED)
async def post_generate_research(
    content_id: UUID,
    payload: GenerateResearchRequest | None = None,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.EDITOR)),
    db: AsyncSession = Depends(get_db),
):
    req = payload or GenerateResearchRequest()
    dossier = await build_research_dossier(
        db,
        workspace_id=ctx.workspace_id,
        content_job_id=content_id,
        claims_override=req.claims_override,
        reference_urls=req.reference_urls,
    )
    return success_response(_dossier_to_dict(dossier))


@router.get("/{content_id}/research")
async def get_job_research(
    content_id: UUID,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.VIEWER)),
    db: AsyncSession = Depends(get_db),
):
    dossier = await get_latest_dossier_for_job(db, ctx.workspace_id, content_id)
    return success_response(_dossier_to_dict(dossier))


@router.post("/{content_id}/script", status_code=status.HTTP_201_CREATED)
async def post_generate_script(
    content_id: UUID,
    payload: GenerateScriptRequest | None = None,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.EDITOR)),
    db: AsyncSession = Depends(get_db),
):
    req = payload or GenerateScriptRequest()
    script = await generate_script_version(
        db,
        workspace_id=ctx.workspace_id,
        content_job_id=content_id,
        storytelling_pattern=req.storytelling_pattern,
        generate_alternative_hooks=req.generate_alternative_hooks,
        script_override_text=req.script_override_text,
    )
    return success_response(_script_to_dict(script))


@router.get("/{content_id}/scripts")
async def get_job_scripts(
    content_id: UUID,
    ctx: WorkspaceContext = Depends(require_role(WorkspaceRole.VIEWER)),
    db: AsyncSession = Depends(get_db),
):
    rows = await list_script_versions(db, ctx.workspace_id, content_id)
    return success_response([_script_to_dict(s) for s in rows])
