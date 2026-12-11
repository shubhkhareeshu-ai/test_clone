"""Storytelling playbook, script generation, and Originality Guard service."""

from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import AppError
from app.integrations.base import LLMRequest
from app.modules.brand_dna.models import BrandDnaVersion
from app.modules.content.models import ContentJob, ScriptVersion, StorytellingTechnique
from app.modules.intelligence.models import ExternalContentItem
from app.modules.intelligence.sanitizer import token_jaccard_similarity
from app.modules.providers.gateway import execute_live_or_none, parse_json_object
from app.modules.research.models import ResearchDossier
from app.modules.strategy.models import StrategyVersion

DEFAULT_STORYTELLING_TECHNIQUES: list[dict[str, Any]] = [
    {
        "name": "mystery-driven",
        "pattern_type": "mystery-driven",
        "description": "Opens with an unexplained anomaly and reveals clues step-by-step.",
        "structure_template": {"beats": ["anomaly_hook", "clue_1", "misdirection", "reveal", "takeaway"]},
    },
    {
        "name": "character-driven",
        "pattern_type": "character-driven",
        "description": "Follows a central builder/subject facing high-stakes decisions.",
        "structure_template": {
            "beats": ["protagonist_stakes", "inciting_shift", "struggle", "climax", "lesson"]
        },
    },
    {
        "name": "conflict-and-resolution",
        "pattern_type": "conflict-and-resolution",
        "description": "Frames competing forces and tracks the decisive turning point.",
        "structure_template": {
            "beats": ["collision_hook", "faction_a", "faction_b", "turning_point", "aftermath"]
        },
    },
    {
        "name": "reverse-chronology",
        "pattern_type": "reverse-chronology",
        "description": "Shows the dramatic outcome first, then rewinds to explain how it happened.",
        "structure_template": {
            "beats": ["outcome_flashforward", "rewind_origin", "escalation", "full_circle"]
        },
    },
    {
        "name": "documentary",
        "pattern_type": "documentary",
        "description": "Evidence-led chronological narration grounded in verified milestones.",
        "structure_template": {"beats": ["thesis_hook", "background", "evidence_arc", "implications"]},
    },
    {
        "name": "emotional-narrative",
        "pattern_type": "emotional-narrative",
        "description": "Highlights human impact and relatable stakes behind technical or social shifts.",
        "structure_template": {"beats": ["empathy_hook", "tension", "human_moment", "resolution"]},
    },
    {
        "name": "curiosity-gap",
        "pattern_type": "curiosity-gap",
        "description": "Poses a counterintuitive gap between expectation and reality.",
        "structure_template": {"beats": ["counterintuitive_hook", "context", "escalating_proof", "payoff"]},
    },
    {
        "name": "open-loop",
        "pattern_type": "open-loop",
        "description": "Plants an unanswered question early and closes it near the climax.",
        "structure_template": {"beats": ["open_loop_hook", "sub_story_1", "sub_story_2", "loop_closure"]},
    },
    {
        "name": "problem-solution",
        "pattern_type": "problem-solution",
        "description": "Diagnoses a concrete viewer pain point and delivers an actionable breakdown.",
        "structure_template": {"beats": ["pain_hook", "why_it_fails", "solution_steps", "cta"]},
    },
    {
        "name": "visual-first",
        "pattern_type": "visual-first",
        "description": "Uses vivid visual metaphors per beat optimized for rapid AI/stock visual cuts.",
        "structure_template": {"beats": ["visual_shock_hook", "spatial_comparison", "climax_visual", "loop"]},
    },
]


async def ensure_storytelling_techniques(db: AsyncSession) -> list[StorytellingTechnique]:
    existing = set((await db.scalars(select(StorytellingTechnique.name))).all())
    added = False
    for item in DEFAULT_STORYTELLING_TECHNIQUES:
        if item["name"] not in existing:
            db.add(StorytellingTechnique(**item))
            added = True
    if added:
        await db.commit()
    return list((await db.scalars(select(StorytellingTechnique).order_by(StorytellingTechnique.name))).all())


async def generate_script_version(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    content_job_id: UUID,
    storytelling_pattern: str = "curiosity-gap",
    generate_alternative_hooks: bool = True,
    script_override_text: str | None = None,
    force_live: bool = False,
) -> ScriptVersion:
    """Generate a versioned, claim-linked, originality-checked script for a ContentJob."""
    await ensure_storytelling_techniques(db)
    job = await db.scalar(
        select(ContentJob).where(ContentJob.id == content_job_id, ContentJob.workspace_id == workspace_id)
    )
    if not job:
        raise AppError("CONTENT_JOB_NOT_FOUND", "Content job not found.", status_code=404)

    brand_dna = await db.scalar(select(BrandDnaVersion).where(BrandDnaVersion.id == job.brand_dna_version_id))
    strategy = await db.scalar(select(StrategyVersion).where(StrategyVersion.id == job.strategy_version_id))
    dossier = await db.scalar(
        select(ResearchDossier)
        .options(selectinload(ResearchDossier.claims))
        .where(ResearchDossier.content_job_id == job.id)
        .order_by(ResearchDossier.version_number.desc())
        .limit(1)
    )
    if not dossier:
        raise AppError(
            "RESEARCH_REQUIRED",
            "A research dossier must exist before script generation.",
            status_code=400,
        )

    job.status = "SCRIPTING"
    claims = list(dossier.claims)
    claim_refs = [
        {"claim_id": str(c.id), "status": c.verification_status, "claim_text": c.claim_text} for c in claims
    ]
    tone = (brand_dna.profile.get("tone_and_style") if brand_dna else None) or "Crisp and engaging"
    audience = (brand_dna.profile.get("target_audience") if brand_dna else None) or "Curious viewers"

    hook = ""
    sections: list[dict[str, Any]] = []
    full_narration = ""
    alt_hooks: list[str] = []

    if script_override_text:
        full_narration = script_override_text.strip()
        hook = full_narration.splitlines()[0]
        sections = [{"section": "custom", "narration": full_narration, "pattern_interrupt": False}]
    else:
        claims_summary = "\n".join(
            f"- [{c.verification_status}] {c.claim_text}" for c in claims[:6]
        )
        duration_hint = (
            "5-minute faceless YouTube deep-dive (~650-750 spoken words in 6 sections)"
            if job.stream_type == "longform_5m"
            else "35-45 second high-retention Reel/Short (~95-120 spoken words in 3-4 punchy sections)"
        )
        prompt = (
            f"Title: {job.title}\n"
            f"Format: {duration_hint}\n"
            f"Storytelling Pattern: {storytelling_pattern}\n"
            f"Tone: {tone}\n"
            f"Audience: {audience}\n"
            f"Concept Prompt: {job.user_concept_prompt or job.title}\n"
            f"Verified Claims:\n{claims_summary or '- No verified claims; stick to high-level concepts'}\n\n"
            "Return strict JSON only:\n"
            '{"hook": "opening line", "alternative_hooks": ["alt1", "alt2"], '
            '"sections": [{"section": "name", "narration": "spoken text", "pattern_interrupt": true}]}'
        )
        llm_res = await execute_live_or_none(
            db,
            provider_type="llm",
            operation="script_generation",
            call_fn=lambda p: p.generate(
                LLMRequest(
                    prompt=prompt,
                    system_prompt="You are a viral faceless video scriptwriter.",
                    max_tokens=1800 if job.stream_type == "longform_5m" else 700,
                    temperature=0.65,
                    response_schema={"type": "object"},
                )
            ),
            content_job_id=job.id,
            force_live=force_live,
        )
        parsed = parse_json_object(llm_res.result.text) if llm_res else None
        if parsed and isinstance(parsed.get("sections"), list) and parsed["sections"]:
            parsed_secs = [
                {
                    "section": str(s.get("section", f"part_{i}"))[:60],
                    "narration": str(s.get("narration", "")).strip(),
                    "pattern_interrupt": bool(s.get("pattern_interrupt", i % 2 == 1)),
                }
                for i, s in enumerate(parsed["sections"], start=1)
                if isinstance(s, dict) and str(s.get("narration", "")).strip()
            ]
            if parsed_secs:
                sections = parsed_secs
                hook = str(parsed.get("hook") or parsed_secs[0]["narration"]).strip()
                full_narration = "\n\n".join(s["narration"] for s in sections)
                if generate_alternative_hooks and isinstance(parsed.get("alternative_hooks"), list):
                    alt_hooks = [str(h).strip() for h in parsed["alternative_hooks"][:3] if str(h).strip()]

    if not sections and job.stream_type == "longform_5m":
        hook = (
            f"Everyone assumes {job.title} follows the old playbook — "
            f"until you look at what the latest evidence actually reveals."
        )
        claim_lines = " ".join(c.claim_text for c in claims[:3])
        sections = [
            {"section": "opening_hook_15s", "narration": hook, "pattern_interrupt": True},
            {
                "section": "context",
                "narration": f"Written for {audience} in a {tone} tone. Here is the real backstory.",
                "pattern_interrupt": False,
            },
            {
                "section": "chapter_1_evidence",
                "narration": f"First, let us examine the verified core facts: {claim_lines}",
                "pattern_interrupt": True,
            },
            {
                "section": "chapter_2_turning_point",
                "narration": "Using a "
                + storytelling_pattern
                + " arc, notice where conventional assumptions break down.",
                "pattern_interrupt": True,
            },
            {
                "section": "chapter_3_implications",
                "narration": (
                    "What does this shift mean over the next 12 months? Three practical takeaways emerge."
                ),
                "pattern_interrupt": True,
            },
            {
                "section": "ending_cta",
                "narration": (
                    "That closes the loop from our opening question — subscribe for the next deep dive."
                ),
                "pattern_interrupt": False,
            },
        ]
        full_narration = "\n\n".join(s["narration"] for s in sections)
    elif not sections:
        hook = f"Stop scrolling: one surprising truth about {job.title}."
        fact_snippet = claims[0].claim_text if claims else job.title
        sections = [
            {"section": "hook_2_5s", "narration": hook, "pattern_interrupt": True},
            {"section": "core_payoff", "narration": fact_snippet, "pattern_interrupt": True},
            {
                "section": "loop_ending",
                "narration": "And that is why the opening shift changes everything.",
                "pattern_interrupt": False,
            },
        ]
        full_narration = "\n\n".join(s["narration"] for s in sections)

    if not alt_hooks and generate_alternative_hooks:
        alt_hooks = [
            f"What nobody tells you about {job.title}...",
            f"In the next few minutes, {job.title} will completely change how you see this space.",
        ]

    # SCRIPT-08: Originality Guard against ingested external content items.
    external_texts = list((await db.scalars(select(ExternalContentItem.sanitized_text).limit(100))).all())
    max_sim = 0.0
    for ext_text in external_texts:
        if ext_text:
            sim = token_jaccard_similarity(full_narration, ext_text)
            if sim > max_sim:
                max_sim = sim
    originality_score = round(1.0 - max_sim, 3)
    originality_passed = max_sim < 0.60

    max_ver = await db.scalar(
        select(func.coalesce(func.max(ScriptVersion.version_number), 0)).where(
            ScriptVersion.content_job_id == job.id
        )
    )
    next_ver = int(max_ver or 0) + 1

    script = ScriptVersion(
        content_job_id=job.id,
        research_dossier_id=dossier.id,
        version_number=next_ver,
        storytelling_pattern=storytelling_pattern,
        hook=hook,
        alternative_hooks=alt_hooks,
        script_content={
            "format": job.format,
            "stream_type": job.stream_type,
            "strategy_version_id": str(strategy.id) if strategy else None,
            "sections": sections,
            "full_narration": full_narration,
        },
        claim_refs=claim_refs,
        originality_score=originality_score,
        originality_passed=originality_passed,
        status="READY" if originality_passed else "ORIGINALITY_FLAGGED",
    )
    db.add(script)
    job.status = "SCRIPT_READY" if originality_passed else "SCRIPT_ORIGINALITY_REVIEW"
    await db.commit()
    await db.refresh(script)
    return script


async def list_script_versions(
    db: AsyncSession, workspace_id: UUID, content_job_id: UUID
) -> list[ScriptVersion]:
    job = await db.scalar(
        select(ContentJob).where(ContentJob.id == content_job_id, ContentJob.workspace_id == workspace_id)
    )
    if not job:
        raise AppError("CONTENT_JOB_NOT_FOUND", "Content job not found.", status_code=404)
    return list(
        (
            await db.scalars(
                select(ScriptVersion)
                .where(ScriptVersion.content_job_id == job.id)
                .order_by(ScriptVersion.version_number.desc())
            )
        ).all()
    )
