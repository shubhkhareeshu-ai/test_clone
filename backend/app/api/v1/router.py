"""API v1 router aggregation."""

from fastapi import APIRouter

from app.modules.analytics.router import router as analytics_router
from app.modules.approvals.router import router as approvals_router
from app.modules.brand_dna.router import router as brand_dna_router
from app.modules.channels.router import accounts_router, channels_router
from app.modules.content.router import router as content_router
from app.modules.infrastructure.router import router as infrastructure_router
from app.modules.intelligence.router import intelligence_router, knowledge_router
from app.modules.learning.router import experiments_router, learning_router
from app.modules.memory.router import router as memory_router
from app.modules.opportunities.router import router as opportunities_router
from app.modules.production.router import router as production_router
from app.modules.providers.router import router as providers_router
from app.modules.publishing.router import router as publishing_router
from app.modules.quality.router import router as quality_router
from app.modules.strategy.router import router as strategy_router
from app.modules.users.router import auth_router, workspace_router
from app.modules.workflows.router import router as workflows_router

api_v1_router = APIRouter()
api_v1_router.include_router(auth_router)
api_v1_router.include_router(workspace_router)
api_v1_router.include_router(channels_router)
api_v1_router.include_router(accounts_router)
api_v1_router.include_router(brand_dna_router)
api_v1_router.include_router(infrastructure_router)
api_v1_router.include_router(providers_router)
api_v1_router.include_router(workflows_router)
api_v1_router.include_router(intelligence_router)
api_v1_router.include_router(knowledge_router)
api_v1_router.include_router(opportunities_router)
api_v1_router.include_router(strategy_router)
api_v1_router.include_router(content_router)
api_v1_router.include_router(production_router)
api_v1_router.include_router(quality_router)
api_v1_router.include_router(approvals_router)
api_v1_router.include_router(publishing_router)
api_v1_router.include_router(analytics_router)
api_v1_router.include_router(memory_router)
api_v1_router.include_router(learning_router)
api_v1_router.include_router(experiments_router)
