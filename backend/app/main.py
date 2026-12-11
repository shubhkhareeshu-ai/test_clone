"""FastAPI application entrypoint."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_v1_router
from app.config import get_settings
from app.core import database as db_module
from app.core.database import Base
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.core.responses import correlation_id_middleware, success_response

# Ensure ORM models are imported for metadata registration.
from app.modules.analytics import models as _analytics_models  # noqa: F401
from app.modules.approvals import models as _approval_models  # noqa: F401
from app.modules.brand_dna import models as _brand_dna_models  # noqa: F401
from app.modules.channels import models as _channel_models  # noqa: F401
from app.modules.content import models as _content_models  # noqa: F401
from app.modules.intelligence import models as _intel_models  # noqa: F401
from app.modules.learning import models as _learning_models  # noqa: F401
from app.modules.memory import models as _memory_models  # noqa: F401
from app.modules.opportunities import models as _opp_models  # noqa: F401
from app.modules.production import models as _prod_models  # noqa: F401
from app.modules.providers import models as _provider_models  # noqa: F401
from app.modules.publishing import models as _pub_models  # noqa: F401
from app.modules.quality import models as _qa_models  # noqa: F401
from app.modules.research import models as _research_models  # noqa: F401
from app.modules.strategy import models as _strategy_models  # noqa: F401
from app.modules.users import audit_models as _audit_models  # noqa: F401
from app.modules.users import models as _user_models  # noqa: F401
from app.modules.workflows import models as _workflow_models  # noqa: F401


@asynccontextmanager
async def lifespan(_: FastAPI):
    if db_module.get_active_database_url().startswith("sqlite"):
        async with db_module.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    yield
    await db_module.engine.dispose()


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging()

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        debug=settings.debug,
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.middleware("http")(correlation_id_middleware)
    register_exception_handlers(app)

    @app.get("/health", tags=["System"])
    async def health():
        return success_response({"status": "ok", "app": settings.app_name, "env": settings.app_env})

    app.include_router(api_v1_router, prefix=settings.api_v1_prefix)
    return app


app = create_app()
