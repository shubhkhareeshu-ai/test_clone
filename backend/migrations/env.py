"""Alembic async migration environment."""

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.ext.asyncio import async_engine_from_config

from app.config import get_settings
from app.core.database import Base, normalize_database_url

# Import all ORM models so metadata is populated.
from app.modules.analytics.models import AnalyticsSnapshot, DiagnosisReport, MetricDefinition  # noqa: F401
from app.modules.approvals.models import Approval  # noqa: F401
from app.modules.brand_dna.models import BrandDnaVersion  # noqa: F401
from app.modules.channels.models import Channel, ConnectedAccount  # noqa: F401
from app.modules.content.models import ContentJob, ScriptVersion, StorytellingTechnique  # noqa: F401
from app.modules.intelligence.models import (  # noqa: F401
    CompetitorSource,
    ExternalContentItem,
    IntelligenceObservation,
    IntelligenceSource,
    KnowledgeEvidence,
    KnowledgeItem,
    SourceFetchRun,
)
from app.modules.learning.models import Experiment, ExperimentResult, LearningRecord  # noqa: F401
from app.modules.memory.models import MemoryEvidence, MemoryItem  # noqa: F401
from app.modules.opportunities.models import ContentOpportunity  # noqa: F401
from app.modules.production.models import (  # noqa: F401
    MediaAsset,
    PublishingPackage,
    RenderJob,
    Scene,
    ScenePlan,
    TimelineEdlVersion,
)
from app.modules.providers.models import ProviderConfig, ProviderUsage  # noqa: F401
from app.modules.publishing.models import PublishingRecord  # noqa: F401
from app.modules.quality.models import QaReport  # noqa: F401
from app.modules.research.models import ResearchClaim, ResearchDossier, ResearchSource  # noqa: F401
from app.modules.strategy.models import StrategyVersion  # noqa: F401
from app.modules.users.audit_models import AuditLog  # noqa: F401
from app.modules.users.models import RefreshToken, User, Workspace, WorkspaceMember  # noqa: F401
from app.modules.workflows.models import (  # noqa: F401
    AgentRun,
    OutboxEvent,
    WorkflowDefinition,
    WorkflowEvent,
    WorkflowRun,
    WorkflowStep,
)

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def get_url() -> str:
    return normalize_database_url(get_settings().database_url)


def run_migrations_offline() -> None:
    url = get_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    configuration = config.get_section(config.config_ini_section) or {}
    configuration["sqlalchemy.url"] = get_url()
    connectable = async_engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
