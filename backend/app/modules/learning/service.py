"""Learning lifecycle, conflict resolution, experiment engine, and 3-tier strategy evolution."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.modules.channels.models import Channel
from app.modules.learning.models import Experiment, ExperimentResult, LearningRecord
from app.modules.memory.service import store_memory_item
from app.modules.strategy.service import create_strategy_version, ensure_active_strategy
from app.modules.users.audit_models import AuditLog

LEVEL_1_PARAMS = {"hook_preference", "scene_duration", "topic_weight"}
LEVEL_2_PARAMS = {"video_format", "storytelling_approach", "content_mix"}
LEVEL_3_PARAMS = {"channel_identity", "permissions", "publishing_authorisation", "security", "code"}


def classify_risk_level(parameter_group: str) -> str:
    if parameter_group in LEVEL_3_PARAMS:
        return "level_3_high"
    if parameter_group in LEVEL_2_PARAMS:
        return "level_2_medium"
    return "level_1_low"


def classify_evidence_strength(sample_size: int) -> str:
    if sample_size >= 10:
        return "strong"
    if sample_size >= 5:
        return "moderate"
    if sample_size >= 3:
        return "weak"
    return "insufficient"


async def create_learning_record(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    channel_id: UUID,
    learning_type: str,
    category: str,
    observation: str,
    hypothesis: str,
    sample_size: int = 1,
    evidence: dict[str, Any] | None = None,
    alternative_explanations: list[str] | None = None,
    proposed_change: dict[str, Any] | None = None,
    conflicting_external_claim: str | None = None,
    is_platform_policy_conflict: bool = False,
) -> LearningRecord:
    channel = await db.scalar(
        select(Channel).where(Channel.id == channel_id, Channel.workspace_id == workspace_id)
    )
    if not channel:
        raise AppError("CHANNEL_NOT_FOUND", "Channel not found in workspace.", status_code=404)

    change = proposed_change or {"parameter_group": "hook_preference", "value": "curiosity-gap"}
    param_group = str(change.get("parameter_group", "hook_preference"))
    risk_level = classify_risk_level(param_group)
    strength = classify_evidence_strength(sample_size)
    # LEARN-02 / 06: Insufficient sample size (<3) must stay PROVISIONAL.
    initial_status = "PROVISIONAL"

    conflict_report: dict[str, Any] | None = None
    if conflicting_external_claim:
        precedence = (
            "official_platform_policy"
            if is_platform_policy_conflict
            else "channel_validated_evidence_over_external_popularity"
        )
        conflict_report = {
            "internal_observation": observation,
            "external_claim": conflicting_external_claim,
            "resolution_rule": precedence,
            "requires_experiment": not is_platform_policy_conflict,
        }

    record = LearningRecord(
        workspace_id=workspace_id,
        channel_id=channel_id,
        learning_type=learning_type,
        category=category,
        observation=observation,
        hypothesis=hypothesis,
        alternative_explanations=alternative_explanations or ["Small sample variance"],
        evidence=evidence or {},
        evidence_strength=strength,
        sample_size=sample_size,
        confidence=0.35 if sample_size < 3 else 0.65,
        risk_level=risk_level,
        status=initial_status,
        proposed_change=change,
        conflict_report=conflict_report,
        approval_status="PENDING" if risk_level != "level_1_low" else "NOT_REQUIRED",
    )
    db.add(record)
    await db.commit()
    await db.refresh(record)
    return record


async def create_experiment(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    learning_record_id: UUID,
    variable_tested: str,
    primary_metric: str,
    baseline_value: float,
    min_improvement_pct: float = 10.0,
    min_evidence_samples: int = 3,
) -> Experiment:
    learning = await db.scalar(
        select(LearningRecord).where(
            LearningRecord.id == learning_record_id,
            LearningRecord.workspace_id == workspace_id,
        )
    )
    if not learning:
        raise AppError("LEARNING_NOT_FOUND", "Learning record not found.", status_code=404)

    exp = Experiment(
        workspace_id=workspace_id,
        learning_record_id=learning.id,
        channel_id=learning.channel_id,
        hypothesis=learning.hypothesis,
        variable_tested=variable_tested,
        baseline_definition={"metric": primary_metric, "baseline_value": baseline_value},
        primary_metric=primary_metric,
        min_evidence_samples=max(2, min_evidence_samples),
        success_criteria={"min_improvement_pct": min_improvement_pct},
        stop_conditions={"max_consecutive_drops": 3},
        risk_level=learning.risk_level,
        status="RUNNING",
    )
    learning.status = "EXPERIMENT_RUNNING"
    db.add(exp)
    await db.commit()
    await db.refresh(exp)
    return exp


async def record_experiment_result(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    experiment_id: UUID,
    content_job_id: UUID,
    measured_values: dict[str, Any],
    notes: str = "",
) -> ExperimentResult:
    exp = await db.scalar(
        select(Experiment).where(Experiment.id == experiment_id, Experiment.workspace_id == workspace_id)
    )
    if not exp:
        raise AppError("EXPERIMENT_NOT_FOUND", "Experiment not found.", status_code=404)

    baseline = float(exp.baseline_definition.get("baseline_value", 0.0))
    observed = measured_values.get(exp.primary_metric)
    if observed is None:
        evaluation = "INCONCLUSIVE"
    elif float(observed) > baseline:
        evaluation = "BEAT_BASELINE"
    else:
        evaluation = "BELOW_BASELINE"

    res = ExperimentResult(
        experiment_id=exp.id,
        content_job_id=content_job_id,
        measured_values=measured_values,
        evaluation=evaluation,
        notes=notes,
    )
    db.add(res)
    await db.commit()
    await db.refresh(res)
    return res


async def evaluate_experiment(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    experiment_id: UUID,
) -> Experiment:
    exp = await db.scalar(
        select(Experiment).where(Experiment.id == experiment_id, Experiment.workspace_id == workspace_id)
    )
    if not exp:
        raise AppError("EXPERIMENT_NOT_FOUND", "Experiment not found.", status_code=404)

    learning = await db.scalar(select(LearningRecord).where(LearningRecord.id == exp.learning_record_id))
    results = list(
        (await db.scalars(select(ExperimentResult).where(ExperimentResult.experiment_id == exp.id))).all()
    )

    valid_values = [
        float(r.measured_values[exp.primary_metric])
        for r in results
        if r.measured_values.get(exp.primary_metric) is not None
    ]
    baseline = float(exp.baseline_definition.get("baseline_value", 0.0))
    min_pct = float(exp.success_criteria.get("min_improvement_pct", 10.0))
    target = baseline * (1.0 + min_pct / 100.0)

    if len(valid_values) < exp.min_evidence_samples:
        outcome = "INCONCLUSIVE"
        if learning:
            learning.status = "INCONCLUSIVE"
    else:
        avg_val = sum(valid_values) / len(valid_values)
        if avg_val >= target:
            outcome = "SUCCESS"
            if learning:
                learning.status = "VALIDATED"
                learning.sample_size = len(valid_values)
                learning.evidence_strength = classify_evidence_strength(len(valid_values))
                learning.confidence = 0.85
        else:
            outcome = "FAILURE"
            if learning:
                learning.status = "REJECTED"
                learning.sample_size = len(valid_values)

    exp.outcome = outcome
    exp.status = "EVALUATED"
    exp.completed_at = datetime.now(UTC)
    await db.commit()
    await db.refresh(exp)
    return exp


async def review_learning_record(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    learning_id: UUID,
    approved: bool,
    reviewer_id: UUID,
) -> LearningRecord:
    learning = await db.scalar(
        select(LearningRecord).where(
            LearningRecord.id == learning_id,
            LearningRecord.workspace_id == workspace_id,
        )
    )
    if not learning:
        raise AppError("LEARNING_NOT_FOUND", "Learning record not found.", status_code=404)
    if learning.risk_level == "level_3_high":
        raise AppError(
            "HIGH_RISK_AUTONOMOUS_BLOCKED",
            "Level 3 changes (identity, permissions, security, code) cannot be modified via learning.",
            status_code=403,
        )
    learning.approval_status = "APPROVED" if approved else "REJECTED"
    if not approved:
        learning.status = "REJECTED"
    db.add(
        AuditLog(
            actor_type="user",
            actor_id=str(reviewer_id),
            action=f"learning.{learning.approval_status.lower()}",
            resource_type="learning_record",
            resource_id=str(learning.id),
            details={"risk_level": learning.risk_level},
        )
    )
    await db.commit()
    await db.refresh(learning)
    return learning


async def apply_learning_to_strategy(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    learning_id: UUID,
    auto_apply_low_risk: bool = True,
    actor_id: str = "learning_engine",
) -> dict[str, Any]:
    """Apply only VALIDATED learnings to create a new StrategyVersion within risk boundaries."""
    learning = await db.scalar(
        select(LearningRecord).where(
            LearningRecord.id == learning_id,
            LearningRecord.workspace_id == workspace_id,
        )
    )
    if not learning:
        raise AppError("LEARNING_NOT_FOUND", "Learning record not found.", status_code=404)

    if learning.status != "VALIDATED":
        raise AppError(
            "LEARNING_NOT_VALIDATED",
            f"Only VALIDATED learnings may update strategy (current status: {learning.status}).",
            status_code=409,
        )
    if learning.risk_level == "level_3_high":
        raise AppError(
            "HIGH_RISK_AUTONOMOUS_BLOCKED",
            "Level 3 high-risk parameters cannot be modified by the learning engine.",
            status_code=403,
        )
    if learning.risk_level == "level_2_medium" and learning.approval_status != "APPROVED":
        raise AppError(
            "HUMAN_APPROVAL_REQUIRED",
            "Level 2 medium-risk strategy updates require explicit human approval.",
            status_code=409,
        )
    if (
        learning.risk_level == "level_1_low"
        and not auto_apply_low_risk
        and learning.approval_status != "APPROVED"
    ):
        raise AppError(
            "AUTONOMOUS_UPDATE_DISABLED",
            "Low-risk autonomous strategy updates are disabled; human approval required.",
            status_code=409,
        )

    channel = await db.scalar(select(Channel).where(Channel.id == learning.channel_id))
    if not channel:
        raise AppError("CHANNEL_NOT_FOUND", "Channel not found.", status_code=404)

    current = await ensure_active_strategy(db, channel)
    updated_strategy = dict(current.strategy)
    param_group = str(learning.proposed_change.get("parameter_group", "hook_preference"))
    new_val = learning.proposed_change.get("value")

    if param_group == "hook_preference" and new_val:
        hooks = list(updated_strategy.get("hook_approaches", []))
        if new_val in hooks:
            hooks.remove(new_val)
        hooks.insert(0, new_val)
        updated_strategy["hook_approaches"] = hooks
    elif param_group == "storytelling_approach" and new_val:
        updated_strategy["storytelling_preferences"] = [new_val]
    else:
        updated_strategy[param_group] = new_val

    new_ver = await create_strategy_version(
        db,
        channel_id=channel.id,
        strategy=updated_strategy,
        change_reason=f"Validated learning {learning.id}: {learning.hypothesis[:180]}",
        origin_learning_id=learning.id,
        actor_id=actor_id,
    )

    await store_memory_item(
        db,
        workspace_id=workspace_id,
        channel_id=channel.id,
        memory_type="procedural",
        category=learning.category,
        content=f"Validated strategy rule ({param_group}={new_val}): {learning.hypothesis}",
        confidence=learning.confidence,
        evidence_quality=0.85,
        source_reference={"learning_id": str(learning.id), "strategy_version": new_ver.version_number},
        evidences=[("validated_experiment", str(learning.id))],
    )

    return {
        "learning_id": str(learning.id),
        "strategy_version_number": new_ver.version_number,
        "strategy": new_ver.strategy,
        "risk_level": learning.risk_level,
    }
