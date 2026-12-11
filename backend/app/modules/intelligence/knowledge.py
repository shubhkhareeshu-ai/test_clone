"""Knowledge extraction, evidence provenance, conflict detection, and validation."""

import re
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import AppError
from app.modules.intelligence.models import (
    ExternalContentItem,
    IntelligenceSource,
    KnowledgeEvidence,
    KnowledgeItem,
)
from app.modules.intelligence.sanitizer import token_jaccard_similarity

_NEGATION_WORDS = {"not", "never", "no", "false", "denied", "banned", "stopped", "declined", "impossible"}


def _classify_knowledge_type(text: str) -> str:
    lower = text.lower()
    if any(w in lower for w in ("will ", "expected to", "forecast", "predict", "by 202")):
        return "prediction"
    if any(w in lower for w in ("i think", "in my opinion", "arguably", "best ", "worst ")):
        return "opinion"
    if any(w in lower for w in ("might ", "could ", "hypothesis", "suggests that")):
        return "hypothesis"
    if re.search(r"\b\d+(\.\d+)?%?\b", lower):
        return "fact"
    return "observation"


def _has_negation(text: str) -> bool:
    tokens = set(re.findall(r"[a-z]+", text.lower()))
    return bool(tokens & _NEGATION_WORDS)


def _claims_conflict(claim_a: str, claim_b: str) -> bool:
    """Detect likely conflict when two claims share subject matter with opposite polarity."""
    sim = token_jaccard_similarity(claim_a, claim_b)
    if sim < 0.35:
        return False
    if _has_negation(claim_a) != _has_negation(claim_b):
        return True
    nums_a = set(re.findall(r"\b\d+(?:\.\d+)?%?\b", claim_a))
    nums_b = set(re.findall(r"\b\d+(?:\.\d+)?%?\b", claim_b))
    return bool(nums_a and nums_b and nums_a != nums_b and sim >= 0.5)


async def extract_knowledge_from_item(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    content_item_id: UUID,
    category: str = "industry_trend",
) -> KnowledgeItem:
    """Extract a structured KnowledgeItem with provenance and conflict checks."""
    item = await db.scalar(select(ExternalContentItem).where(ExternalContentItem.id == content_item_id))
    if not item:
        raise AppError("CONTENT_ITEM_NOT_FOUND", "External content item not found.", status_code=404)

    source = await db.scalar(select(IntelligenceSource).where(IntelligenceSource.id == item.source_id))
    if not source or source.workspace_id != workspace_id:
        raise AppError("SOURCE_NOT_FOUND", "Associated source not found in workspace.", status_code=404)

    claim_text = item.sanitized_text or item.title
    k_type = _classify_knowledge_type(claim_text)
    initial_status = "OUTDATED" if item.is_outdated else "EXTRACTED"

    knowledge = KnowledgeItem(
        workspace_id=workspace_id,
        scope_channel_id=source.channel_id,
        category=category,
        claim_text=claim_text,
        knowledge_type=k_type,
        confidence=round(min(0.95, max(0.2, source.reliability_score)), 2),
        verification_status=initial_status,
        relevance_score=0.75,
        contradiction_refs=[],
    )
    db.add(knowledge)
    await db.flush()

    db.add(
        KnowledgeEvidence(
            knowledge_item_id=knowledge.id,
            external_content_item_id=item.id,
            evidence_type="supporting",
            relevance=0.85,
            note=f"Extracted from {source.name} ({item.canonical_url})",
        )
    )

    # Check existing knowledge items in the same scope for conflicts (EXT-12).
    if not item.is_outdated:
        existing_rows = (
            await db.scalars(
                select(KnowledgeItem).where(
                    KnowledgeItem.workspace_id == workspace_id,
                    KnowledgeItem.scope_channel_id == source.channel_id,
                    KnowledgeItem.id != knowledge.id,
                    KnowledgeItem.verification_status.in_(["EXTRACTED", "VERIFIED", "CONTRADICTED"]),
                )
            )
        ).all()
        conflicts: list[str] = []
        for other in existing_rows:
            if _claims_conflict(knowledge.claim_text, other.claim_text):
                conflicts.append(str(other.id))
                other_refs = list(other.contradiction_refs or [])
                if str(knowledge.id) not in other_refs:
                    other_refs.append(str(knowledge.id))
                other.contradiction_refs = other_refs
                other.verification_status = "CONTRADICTED"
                db.add(
                    KnowledgeEvidence(
                        knowledge_item_id=other.id,
                        external_content_item_id=item.id,
                        evidence_type="contradicting",
                        relevance=0.8,
                        note=f"Conflicting evidence from {item.canonical_url}",
                    )
                )
        if conflicts:
            knowledge.contradiction_refs = conflicts
            knowledge.verification_status = "CONTRADICTED"

    await db.commit()
    return await get_knowledge_item(db, workspace_id, knowledge.id)


async def get_knowledge_item(db: AsyncSession, workspace_id: UUID, knowledge_id: UUID) -> KnowledgeItem:
    item = await db.scalar(
        select(KnowledgeItem)
        .options(selectinload(KnowledgeItem.evidences))
        .where(KnowledgeItem.id == knowledge_id, KnowledgeItem.workspace_id == workspace_id)
    )
    if not item:
        raise AppError("KNOWLEDGE_NOT_FOUND", "Knowledge item not found.", status_code=404)
    return item


async def list_knowledge_items(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    channel_id: UUID | None = None,
    status_filter: str | None = None,
    include_outdated: bool = False,
) -> list[KnowledgeItem]:
    stmt = (
        select(KnowledgeItem)
        .options(selectinload(KnowledgeItem.evidences))
        .where(KnowledgeItem.workspace_id == workspace_id)
        .order_by(KnowledgeItem.created_at.desc())
    )
    if channel_id:
        stmt = stmt.where(KnowledgeItem.scope_channel_id == channel_id)
    if status_filter:
        stmt = stmt.where(KnowledgeItem.verification_status == status_filter)
    elif not include_outdated:
        stmt = stmt.where(KnowledgeItem.verification_status.notin_(["OUTDATED", "REJECTED", "ARCHIVED"]))
    return list((await db.scalars(stmt)).all())


async def review_knowledge_item(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    knowledge_id: UUID,
    target_status: str,
    note: str = "",
) -> KnowledgeItem:
    item = await get_knowledge_item(db, workspace_id, knowledge_id)
    allowed = {"VERIFIED", "UNVERIFIED", "CONTRADICTED", "OUTDATED", "IRRELEVANT", "REJECTED", "ARCHIVED"}
    if target_status not in allowed:
        raise AppError("INVALID_STATUS", f"Unsupported knowledge status '{target_status}'.")

    if target_status == "VERIFIED":
        supporting = [e for e in item.evidences if e.evidence_type == "supporting"]
        if not supporting:
            raise AppError(
                "MISSING_EVIDENCE",
                "Unsupported claims cannot be marked VERIFIED without supporting source evidence.",
                status_code=400,
            )

    item.verification_status = target_status
    item.review_at = datetime.now(UTC)
    if note:
        db.add(
            KnowledgeEvidence(
                knowledge_item_id=item.id,
                evidence_type="review_note",
                relevance=1.0,
                note=note[:500],
            )
        )
    await db.commit()
    return await get_knowledge_item(db, workspace_id, item.id)
