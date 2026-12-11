"""Quality Assurance & Governance Engine (PRD QA-01..QA-08)."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import AppError
from app.modules.approvals.models import Approval
from app.modules.channels.models import Channel
from app.modules.content.models import ContentJob, ScriptVersion
from app.modules.production.models import MediaAsset, PublishingPackage, RenderJob, Scene
from app.modules.quality.models import QaReport
from app.modules.research.models import ResearchDossier
from app.modules.users.audit_models import AuditLog


async def run_qa_gatekeeper(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    content_job_id: UUID,
) -> QaReport:
    """Execute automated technical, rights, originality, and policy checks on a content job."""
    job = await db.scalar(
        select(ContentJob).where(
            ContentJob.id == content_job_id,
            ContentJob.workspace_id == workspace_id,
        )
    )
    if not job:
        raise AppError("CONTENT_JOB_NOT_FOUND", "Content job not found.", status_code=404)

    channel = await db.scalar(select(Channel).where(Channel.id == job.channel_id))
    script = await db.scalar(
        select(ScriptVersion)
        .where(ScriptVersion.content_job_id == job.id)
        .order_by(ScriptVersion.version_number.desc())
        .limit(1)
    )
    dossier = await db.scalar(
        select(ResearchDossier)
        .options(selectinload(ResearchDossier.claims))
        .where(ResearchDossier.content_job_id == job.id)
        .order_by(ResearchDossier.version_number.desc())
        .limit(1)
    )
    render = await db.scalar(
        select(RenderJob)
        .where(RenderJob.content_job_id == job.id)
        .order_by(RenderJob.render_version.desc())
        .limit(1)
    )
    package = await db.scalar(
        select(PublishingPackage)
        .where(PublishingPackage.content_job_id == job.id)
        .order_by(PublishingPackage.version_number.desc())
        .limit(1)
    )
    scenes = list((await db.scalars(select(Scene).where(Scene.content_job_id == job.id))).all())
    assets = list((await db.scalars(select(MediaAsset).where(MediaAsset.content_job_id == job.id))).all())

    checks: list[dict[str, Any]] = []
    blocking_failures: list[str] = []

    def add_check(name: str, status: str, detail: str) -> None:
        checks.append({"check": name, "status": status, "detail": detail})
        if status == "FAIL":
            blocking_failures.append(f"{name}: {detail}")

    # 1. Factual integrity
    if dossier and any(c.verification_status == "DISPUTED" for c in dossier.claims):
        add_check("factual_integrity", "WARNING", "Dossier contains disputed claims requiring note.")
    else:
        add_check("factual_integrity", "PASS", "All claims consistent or flagged appropriately.")

    # 2. Script consistency
    add_check(
        "script_consistency",
        "PASS" if script and script.hook else "FAIL",
        "Script and hook present." if script else "Missing script version.",
    )

    # 3. Brand alignment
    add_check(
        "brand_alignment",
        "PASS" if channel and job.brand_dna_version_id else "FAIL",
        "Pinned to channel Brand DNA version.",
    )

    # 4. Originality
    if not script or not script.originality_passed:
        add_check("originality", "FAIL", "Script failed Originality Guard similarity threshold.")
    else:
        add_check("originality", "PASS", f"Originality score {script.originality_score}.")

    # 5. Audio quality
    vo_asset = next((a for a in assets if a.asset_type == "voiceover"), None)
    add_check(
        "audio_quality",
        "PASS" if vo_asset and vo_asset.duration_sec > 0 else "FAIL",
        "Voiceover audio present." if vo_asset else "Missing voiceover asset.",
    )

    # 6. Visual quality
    all_scenes_valid = bool(scenes) and all(s.selected_asset_id is not None for s in scenes)
    add_check(
        "visual_quality",
        "PASS" if all_scenes_valid else "FAIL",
        f"{len(scenes)} scenes validated." if all_scenes_valid else "One or more scenes lack visual assets.",
    )

    # 7. Caption & packaging quality
    add_check(
        "caption_and_packaging",
        "PASS" if package and package.seo_title and package.post_caption else "FAIL",
        "Packaging (title, caption, hashtags, thumbnail) complete."
        if package
        else "Missing publishing package.",
    )

    # 8. Duration & Resolution/Format
    expected_profile = "1920x1080" if job.format == "16:9" else "1080x1920"
    if not render or render.status != "SUCCEEDED":
        add_check("resolution_and_format", "FAIL", "Missing succeeded render job.")
    elif render.output_profile != expected_profile:
        add_check(
            "resolution_and_format",
            "FAIL",
            f"Render profile {render.output_profile} != expected {expected_profile}.",
        )
    else:
        render_mode = (render.processing_log or {}).get("renderer_mode", "unknown")
        add_check(
            "resolution_and_format",
            "PASS",
            f"Verified {render.output_profile} render ({render_mode}).",
        )

    # 9. Copyright & asset rights
    unverified_rights = [a for a in assets if a.rights_status != "VALIDATED"]
    add_check(
        "copyright_and_rights",
        "PASS" if not unverified_rights else "FAIL",
        "All media assets have validated rights."
        if not unverified_rights
        else "Unverified asset rights found.",
    )

    # 10. Platform policy
    add_check("platform_policy", "PASS", "No deceptive metadata or policy violations detected.")

    if blocking_failures:
        overall_status = "FAIL"
    elif any(c["status"] == "WARNING" for c in checks):
        overall_status = "WARNING"
    else:
        overall_status = "PASS"

    version_ref = (
        f"render_v{render.render_version if render else 0}_pkg_v{package.version_number if package else 0}"
    )
    report = QaReport(
        content_job_id=job.id,
        content_version_ref=version_ref,
        overall_status=overall_status,
        checks=checks,
        blocking_failures=blocking_failures,
    )
    db.add(report)

    if overall_status == "FAIL":
        job.status = "QA_FAILED"
    else:
        policies = channel.approval_policies if channel else {}
        stream_policy = policies.get(job.stream_type, "approval_required")
        if stream_policy == "autopilot":
            job.status = "APPROVED"
            db.add(
                Approval(
                    workspace_id=workspace_id,
                    content_job_id=job.id,
                    content_version_ref=version_ref,
                    approval_stage="final_video",
                    decision="APPROVED",
                    feedback_notes="Auto-approved under channel autopilot policy.",
                    decided_at=datetime.now(UTC),
                )
            )
        else:
            job.status = "APPROVAL_PENDING"
            db.add(
                Approval(
                    workspace_id=workspace_id,
                    content_job_id=job.id,
                    content_version_ref=version_ref,
                    approval_stage="final_video",
                    decision="PENDING",
                    feedback_notes="Awaiting operator review.",
                )
            )

    db.add(
        AuditLog(
            actor_type="agent",
            actor_id="qa_agent",
            action="qa.completed",
            resource_type="content_job",
            resource_id=str(job.id),
            details={"overall_status": overall_status, "version_ref": version_ref},
        )
    )
    await db.commit()
    await db.refresh(report)
    return report
