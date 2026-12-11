"""Research dossier generation and factual claim verification service."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import AppError
from app.integrations.base import LLMRequest, SearchRequest
from app.modules.content.models import ContentJob
from app.modules.intelligence.models import ExternalContentItem, KnowledgeItem
from app.modules.intelligence.sanitizer import canonicalize_url, sanitize_external_text
from app.modules.providers.gateway import execute_live_or_none, parse_json_object
from app.modules.research.models import ResearchClaim, ResearchDossier, ResearchSource


async def build_research_dossier(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    content_job_id: UUID,
    claims_override: list[dict[str, Any]] | None = None,
    reference_urls: list[str] | None = None,
    force_live: bool = False,
) -> ResearchDossier:
    """Assemble a versioned, source-backed ResearchDossier for a ContentJob."""
    job = await db.scalar(
        select(ContentJob).where(ContentJob.id == content_job_id, ContentJob.workspace_id == workspace_id)
    )
    if not job:
        raise AppError("CONTENT_JOB_NOT_FOUND", "Content job not found.", status_code=404)

    job.status = "RESEARCHING"
    max_ver = await db.scalar(
        select(func.coalesce(func.max(ResearchDossier.version_number), 0)).where(
            ResearchDossier.content_job_id == job.id
        )
    )
    next_ver = int(max_ver or 0) + 1

    raw_claims: list[dict[str, Any]] = []
    live_timeline: list[dict[str, str]] = [{"phase": "Current", "summary": job.title}]
    live_summary: str | None = None

    if claims_override is not None:
        raw_claims = claims_override
    else:
        knowledge_rows = (
            await db.scalars(
                select(KnowledgeItem)
                .options(selectinload(KnowledgeItem.evidences))
                .where(
                    KnowledgeItem.workspace_id == workspace_id,
                    KnowledgeItem.verification_status.in_(["VERIFIED", "EXTRACTED", "CONTRADICTED"]),
                )
                .order_by(KnowledgeItem.confidence.desc())
                .limit(6)
            )
        ).all()

        for k in knowledge_rows:
            mapped_status = (
                "VERIFIED"
                if k.verification_status == "VERIFIED"
                else "DISPUTED"
                if k.verification_status == "CONTRADICTED"
                else "PARTIALLY_SUPPORTED"
            )
            sources_list: list[dict[str, str]] = []
            for ev in k.evidences:
                if ev.external_content_item_id:
                    ext = await db.scalar(
                        select(ExternalContentItem).where(
                            ExternalContentItem.id == ev.external_content_item_id
                        )
                    )
                    if ext:
                        sources_list.append({"url": ext.canonical_url, "title": ext.title, "note": ev.note})
            raw_claims.append(
                {
                    "claim_text": k.claim_text,
                    "claim_type": k.knowledge_type,
                    "verification_status": mapped_status,
                    "confidence": k.confidence,
                    "sources": sources_list,
                }
            )

        for ref_url in reference_urls or []:
            clean_ref = canonicalize_url(ref_url)
            raw_claims.append(
                {
                    "claim_text": f"User-supplied reference context for: {job.title}",
                    "claim_type": "observation",
                    "verification_status": "PARTIALLY_SUPPORTED",
                    "confidence": 0.65,
                    "sources": [
                        {"url": clean_ref, "title": "Operator Reference Link", "note": "Provided in brief"}
                    ],
                }
            )

        # Live Google News RSS search + LLM synthesis when running live.
        search_res = await execute_live_or_none(
            db,
            provider_type="search",
            operation="topic_search",
            call_fn=lambda p: p.search(SearchRequest(query=job.title, limit=5)),
            content_job_id=job.id,
            force_live=force_live,
        )
        rss_items = (search_res.result if search_res and isinstance(search_res.result, list) else [])
        for item in rss_items[:4]:
            url = str(item.get("url") or "").strip()
            title = str(item.get("title") or "").strip()
            if not url or not title:
                continue
            raw_claims.append(
                {
                    "claim_text": title,
                    "claim_type": "news_report",
                    "verification_status": "PARTIALLY_SUPPORTED",
                    "confidence": 0.72,
                    "sources": [
                        {
                            "url": url,
                            "title": title,
                            "note": str(item.get("published_at") or "Google News RSS"),
                        }
                    ],
                }
            )

        if rss_items or job.user_concept_prompt:
            sources_ctx = "\n".join(
                f"- {i.get('title')} ({i.get('url')})" for i in rss_items[:5] if i.get("url")
            )
            prompt = (
                f"Research topic: {job.title}\n"
                f"Concept brief: {job.user_concept_prompt or 'General explainer'}\n"
                f"Retrieved sources:\n{sources_ctx or 'None'}\n\n"
                "Return strict JSON with keys: "
                '{"research_summary": "...", "timeline": [{"phase": "...", "summary": "..."}], '
                '"extra_claims": [{"claim_text": "...", "source_index": 0, "confidence": 0.75}]}'
            )
            llm_res = await execute_live_or_none(
                db,
                provider_type="llm",
                operation="research_synthesis",
                call_fn=lambda p: p.generate(
                    LLMRequest(
                        prompt=prompt,
                        system_prompt="You are a meticulous fact-checking researcher.",
                        max_tokens=900,
                        temperature=0.3,
                        response_schema={"type": "object"},
                    )
                ),
                content_job_id=job.id,
                force_live=force_live,
            )
            parsed = parse_json_object(llm_res.result.text) if llm_res else None
            if parsed:
                if parsed.get("research_summary"):
                    live_summary = sanitize_external_text(str(parsed["research_summary"]))[:1500]
                if isinstance(parsed.get("timeline"), list) and parsed["timeline"]:
                    live_timeline = [
                        {
                            "phase": str(t.get("phase", "Phase"))[:60],
                            "summary": sanitize_external_text(str(t.get("summary", "")))[:300],
                        }
                        for t in parsed["timeline"][:5]
                        if isinstance(t, dict)
                    ] or live_timeline
                for ec in parsed.get("extra_claims") or []:
                    if not isinstance(ec, dict) or not ec.get("claim_text"):
                        continue
                    src_idx = ec.get("source_index")
                    linked_sources: list[dict[str, str]] = []
                    if isinstance(src_idx, int) and 0 <= src_idx < len(rss_items):
                        item = rss_items[src_idx]
                        if item.get("url"):
                            linked_sources.append(
                                {
                                    "url": str(item["url"]),
                                    "title": str(item.get("title") or "Referenced Source"),
                                    "note": "LLM-synthesized from live search",
                                }
                            )
                    raw_claims.append(
                        {
                            "claim_text": str(ec["claim_text"]),
                            "claim_type": "fact" if linked_sources else "hypothesis",
                            "verification_status": "VERIFIED" if linked_sources else "UNVERIFIED",
                            "confidence": min(0.95, float(ec.get("confidence", 0.7))),
                            "sources": linked_sources,
                        }
                    )

    if not raw_claims:
        raw_claims.append(
            {
                "claim_text": f"Preliminary hypothesis regarding {job.title} awaiting external verification.",
                "claim_type": "hypothesis",
                "verification_status": "UNVERIFIED",
                "confidence": 0.35,
                "sources": [],
            }
        )

    # RES-06: Flag dossier for human review if essential claims are disputed or unverified.
    needs_review = any(c.get("verification_status") in {"DISPUTED", "UNVERIFIED"} for c in raw_claims)
    avg_conf = round(sum(float(c.get("confidence", 0.5)) for c in raw_claims) / len(raw_claims), 2)
    gaps = [c["claim_text"] for c in raw_claims if c.get("verification_status") in {"UNVERIFIED", "DISPUTED"}]

    dossier = ResearchDossier(
        content_job_id=job.id,
        version_number=next_ver,
        research_question=f"What are the verified facts, timeline, and core insights behind: {job.title}?",
        topic_background=sanitize_external_text(job.user_concept_prompt or job.title),
        research_summary=(
            live_summary
            or f"Compiled {len(raw_claims)} claims for '{job.title}' ({job.stream_type})."
        ),
        timeline=live_timeline,
        knowledge_gaps=gaps,
        confidence=avg_conf,
        requires_human_review=needs_review,
        status="NEEDS_REVIEW" if needs_review else "READY",
    )
    db.add(dossier)
    await db.flush()

    now = datetime.now(UTC)
    for c_data in raw_claims:
        sources = c_data.get("sources") or []
        status = str(c_data.get("verification_status", "UNVERIFIED"))
        # RES-04: Never mark a claim VERIFIED if it has no source references.
        if status == "VERIFIED" and not sources:
            status = "UNVERIFIED"
            dossier.requires_human_review = True
            dossier.status = "NEEDS_REVIEW"

        claim = ResearchClaim(
            research_dossier_id=dossier.id,
            claim_text=sanitize_external_text(str(c_data["claim_text"])),
            claim_type=str(c_data.get("claim_type", "fact")),
            verification_status=status,
            confidence=float(c_data.get("confidence", 0.5)),
        )
        db.add(claim)
        await db.flush()

        for src in sources:
            db.add(
                ResearchSource(
                    research_claim_id=claim.id,
                    source_url=canonicalize_url(str(src["url"])),
                    source_title=sanitize_external_text(str(src.get("title", "")))[:400],
                    accessed_at=now,
                    evidence_note=sanitize_external_text(str(src.get("note", "")))[:500],
                )
            )

    job.status = "RESEARCH_READY"
    await db.commit()
    return await get_research_dossier(db, workspace_id, dossier.id)


async def get_research_dossier(db: AsyncSession, workspace_id: UUID, dossier_id: UUID) -> ResearchDossier:
    dossier = await db.scalar(
        select(ResearchDossier)
        .options(selectinload(ResearchDossier.claims).selectinload(ResearchClaim.sources))
        .where(ResearchDossier.id == dossier_id)
    )
    if not dossier:
        raise AppError("RESEARCH_DOSSIER_NOT_FOUND", "Research dossier not found.", status_code=404)
    job = await db.scalar(
        select(ContentJob).where(
            ContentJob.id == dossier.content_job_id,
            ContentJob.workspace_id == workspace_id,
        )
    )
    if not job:
        raise AppError("RESEARCH_DOSSIER_NOT_FOUND", "Research dossier not found.", status_code=404)
    return dossier


async def get_latest_dossier_for_job(
    db: AsyncSession, workspace_id: UUID, content_job_id: UUID
) -> ResearchDossier:
    dossier = await db.scalar(
        select(ResearchDossier)
        .options(selectinload(ResearchDossier.claims).selectinload(ResearchClaim.sources))
        .where(ResearchDossier.content_job_id == content_job_id)
        .order_by(ResearchDossier.version_number.desc())
        .limit(1)
    )
    if not dossier:
        raise AppError(
            "RESEARCH_DOSSIER_NOT_FOUND", "No research dossier exists for this content job.", status_code=404
        )
    return await get_research_dossier(db, workspace_id, dossier.id)
