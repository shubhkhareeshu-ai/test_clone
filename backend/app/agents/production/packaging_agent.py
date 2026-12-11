"""Packaging Sub-Agent: creates CTR Thumbnail, SEO Title, Caption, Tags & Hashtags via ProviderGateway."""

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import AgentContract, AgentExecutionContext, persist_media_asset
from app.core.exceptions import AppError
from app.integrations.base import ImageRequest, LLMRequest
from app.integrations.image.providers import StubImageProvider
from app.modules.brand_dna.models import BrandDnaVersion
from app.modules.content.models import ContentJob, ScriptVersion
from app.modules.production.models import PublishingPackage
from app.modules.providers.gateway import execute_live_or_none, parse_json_object


class PackagingAgent(AgentContract):
    agent_id = "packaging_agent"
    agent_version = "1.1"

    def __init__(self, image_provider=None) -> None:
        self._explicit_provider = image_provider is not None
        self.image_provider = image_provider or StubImageProvider("stub_image")

    async def execute(
        self,
        db: AsyncSession,
        task_input: dict[str, Any],
        execution_context: AgentExecutionContext,
    ) -> dict[str, Any]:
        job = await db.scalar(select(ContentJob).where(ContentJob.id == execution_context.content_job_id))
        if not job:
            raise AppError("CONTENT_JOB_NOT_FOUND", "Content job not found.", status_code=404)

        brand_dna = await db.scalar(
            select(BrandDnaVersion).where(BrandDnaVersion.id == job.brand_dna_version_id)
        )
        script = await db.scalar(
            select(ScriptVersion)
            .where(ScriptVersion.content_job_id == job.id)
            .order_by(ScriptVersion.version_number.desc())
            .limit(1)
        )
        genre = (brand_dna.genre_topic if brand_dna else "") or "Tech"
        aspect = "16:9" if job.format == "16:9" else "9:16"
        hook_line = script.hook if script else job.title
        force_live = bool(task_input.get("force_live"))

        # 1. Optional live LLM SEO & packaging generation.
        clean_tag = "".join(ch for ch in genre.replace(" ", "") if ch.isalnum()) or "DeepDive"
        hashtags = [f"#{clean_tag}", "#Explained", "#Shorts" if job.format == "9:16" else "#Documentary"]
        tags = [genre.lower(), job.stream_type, "ai-researched", "faceless"]
        seo_title = str(task_input.get("seo_title") or job.title[:95])
        thumb_prompt = f"High-CTR bold visual thumbnail for '{job.title}' ({genre}), cinematic contrast"
        llm_caption: str | None = None

        llm_prompt = (
            f"Video title: {job.title}\nGenre: {genre}\nFormat: {job.format}\nHook: {hook_line}\n"
            "Generate viral packaging as strict JSON:\n"
            '{"seo_title": "max 90 chars", "thumbnail_prompt": "vivid image prompt", '
            '"post_caption": "engaging summary", "hashtags": ["#Tag1", "#Tag2"], "tags": ["k1", "k2"]}'
        )
        llm_res = await execute_live_or_none(
            db,
            provider_type="llm",
            operation="packaging_seo",
            call_fn=lambda p: p.generate(
                LLMRequest(
                    prompt=llm_prompt,
                    system_prompt="You are a YouTube & Instagram Reels growth strategist.",
                    max_tokens=450,
                    temperature=0.6,
                    response_schema={"type": "object"},
                )
            ),
            content_job_id=job.id,
            force_live=force_live,
        )
        parsed = parse_json_object(llm_res.result.text) if llm_res else None
        if parsed:
            if not task_input.get("seo_title") and parsed.get("seo_title"):
                seo_title = str(parsed["seo_title"]).strip()[:95]
            if parsed.get("thumbnail_prompt"):
                thumb_prompt = str(parsed["thumbnail_prompt"]).strip()[:400]
            if parsed.get("post_caption"):
                llm_caption = str(parsed["post_caption"]).strip()
            if isinstance(parsed.get("hashtags"), list) and parsed["hashtags"]:
                hashtags = [str(h).strip() for h in parsed["hashtags"][:6] if str(h).strip()]
            if isinstance(parsed.get("tags"), list) and parsed["tags"]:
                tags = [str(t).strip() for t in parsed["tags"][:8] if str(t).strip()]

        # 2. Generate thumbnail via Image gateway (fallback to stub when offline/test).
        thumb_req = ImageRequest(prompt=thumb_prompt, aspect_ratio=aspect)
        thumb_out: dict[str, Any] | None = None
        if not self._explicit_provider:
            gw_img = await execute_live_or_none(
                db,
                provider_type="image",
                operation="thumbnail_gen",
                call_fn=lambda p: p.generate(thumb_req),
                content_job_id=job.id,
                force_live=force_live,
            )
            if gw_img and isinstance(gw_img.result, dict) and gw_img.result.get("image_bytes"):
                thumb_out = gw_img.result
        if thumb_out is None:
            thumb_out = await self.image_provider.generate(thumb_req)

        thumb_asset = await persist_media_asset(
            db,
            ctx=execution_context,
            scene_id=None,
            provider=thumb_out.get("provider_id", self.image_provider.provider_id),
            asset_type="thumbnail",
            filename="thumbnail.png",
            data=thumb_out["image_bytes"],
            mime_type=thumb_out.get("mime_type", "image/png"),
            prompt=thumb_prompt,
            metadata_json={"overlay_text": seo_title[:36].upper()},
        )

        # Build chapters for 5-min YouTube videos.
        chapters: list[dict[str, str]] = []
        if job.stream_type == "longform_5m" and script:
            sec_list = script.script_content.get("sections", [])
            t_sec = 0
            for sec in sec_list:
                mm, ss = divmod(t_sec, 60)
                chapters.append({"timestamp": f"{mm:02d}:{ss:02d}", "title": str(sec.get("section", "Part"))})
                t_sec += 45

        chapter_lines = "\n".join(f"{c['timestamp']} {c['title']}" for c in chapters)
        base_caption = llm_caption or hook_line
        post_caption = f"{base_caption}\n\n" + (f"Chapters:\n{chapter_lines}\n\n" if chapter_lines else "")
        post_caption += " ".join(hashtags)

        max_ver = await db.scalar(
            select(func.coalesce(func.max(PublishingPackage.version_number), 0)).where(
                PublishingPackage.content_job_id == job.id
            )
        )
        pkg = PublishingPackage(
            content_job_id=job.id,
            version_number=int(max_ver or 0) + 1,
            thumbnail_asset_id=thumb_asset.id,
            seo_title=seo_title,
            post_caption=post_caption.strip(),
            tags=tags,
            hashtags=hashtags,
            chapters=chapters,
        )
        db.add(pkg)
        await db.commit()
        await db.refresh(pkg)

        return {
            "package_id": str(pkg.id),
            "version_number": pkg.version_number,
            "thumbnail_asset_id": str(thumb_asset.id),
            "seo_title": pkg.seo_title,
            "hashtags": pkg.hashtags,
        }
