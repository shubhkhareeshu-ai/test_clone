"""Database engine, async session management, declarative base, and hot-switch support."""

import asyncio
import os
import sys
from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Any

from sqlalchemy import JSON, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.config import get_settings

# Portable JSON type: uses JSONB on PostgreSQL and JSON on SQLite.
JSONBType = JSON().with_variant(JSONB(), "postgresql")


class Base(DeclarativeBase):
    """Base ORM declarative class."""

    type_annotation_map = {
        dict[str, Any]: JSONBType,
        list[Any]: JSONBType,
    }


_RUNTIME_DATABASE_URL: str | None = None


def normalize_database_url(url: str) -> str:
    """Use asyncpg on Windows ProactorEventLoop instead of psycopg async (which requires Selector loop)."""
    if sys.platform == "win32":
        if url.startswith("postgresql+psycopg://"):
            return "postgresql+asyncpg://" + url[len("postgresql+psycopg://") :]
        if url.startswith("postgresql://"):
            return "postgresql+asyncpg://" + url[len("postgresql://") :]
    return url


def get_active_database_url() -> str:
    """Return the active SQLAlchemy URL (runtime override takes precedence over Settings)."""
    return normalize_database_url(_RUNTIME_DATABASE_URL or get_settings().database_url)


def _create_engine(url: str | None = None) -> AsyncEngine:
    target_url = normalize_database_url(url or get_active_database_url())
    settings = get_settings()
    kwargs: dict[str, Any] = {
        "echo": settings.database_echo,
        "future": True,
    }
    if target_url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    else:
        kwargs["pool_pre_ping"] = True
    return create_async_engine(target_url, **kwargs)


engine: AsyncEngine = _create_engine()
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def verify_database_connection(url: str) -> dict[str, Any]:
    """Probe database connectivity with a short-lived engine."""
    probe: AsyncEngine | None = None
    try:
        probe = _create_engine(url)
        async with probe.connect() as conn:
            await conn.execute(text("SELECT 1"))
            dialect = conn.dialect.name
        return {"connected": True, "dialect": dialect}
    except Exception as exc:
        dialect = "postgresql" if url.startswith("postgresql") else "sqlite"
        return {"connected": False, "dialect": dialect, "error": str(exc)}
    finally:
        if probe is not None:
            await probe.dispose()


async def run_alembic_upgrade(target_url: str) -> None:
    """Apply Alembic migrations (`upgrade head`) cleanly against target_url in a subprocess."""
    backend_dir = Path(__file__).resolve().parents[2]
    env = os.environ.copy()
    env["DATABASE_URL"] = normalize_database_url(target_url)
    proc = await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        "alembic",
        "upgrade",
        "head",
        cwd=str(backend_dir),
        env=env,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=90.0)
    if proc.returncode != 0:
        err = (
            stderr.decode("utf-8", errors="replace").strip()
            or stdout.decode("utf-8", errors="replace").strip()
        )
        raise RuntimeError(f"Alembic migration failed: {err}")


async def switch_database_url(new_url: str, *, apply_migrations: bool = True) -> dict[str, Any]:
    """Hot-switch the active SQLAlchemy engine and session factory to a verified DB URL."""
    global engine, _RUNTIME_DATABASE_URL

    normalized_url = normalize_database_url(new_url)
    probe_result = await verify_database_connection(normalized_url)
    if not probe_result["connected"]:
        raise RuntimeError(probe_result.get("error") or f"Cannot connect to database URL: {normalized_url}")

    migrations_applied = False
    if apply_migrations and not normalized_url.startswith("sqlite"):
        await run_alembic_upgrade(normalized_url)
        migrations_applied = True
    elif normalized_url.startswith("sqlite"):
        sqlite_probe = _create_engine(normalized_url)
        try:
            async with sqlite_probe.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
        finally:
            await sqlite_probe.dispose()

    new_engine = _create_engine(normalized_url)
    old_engine = engine
    _RUNTIME_DATABASE_URL = normalized_url
    engine = new_engine
    AsyncSessionLocal.configure(bind=new_engine)
    os.environ["DATABASE_URL"] = normalized_url
    get_settings.cache_clear()
    await old_engine.dispose()

    return {
        "connected": True,
        "dialect": probe_result["dialect"],
        "migrations_applied": migrations_applied,
    }


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Yield an async database session."""
    async with AsyncSessionLocal() as session:
        yield session
