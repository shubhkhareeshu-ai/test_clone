"""Async Redis client helper and live connectivity check."""

import time
from typing import Any

import redis.asyncio as aioredis

from app.config import get_settings

_RUNTIME_REDIS_URL: str | None = None


def set_runtime_redis_url(url: str | None) -> None:
    """Override active Redis URL in-process without requiring a server restart."""
    global _RUNTIME_REDIS_URL
    _RUNTIME_REDIS_URL = url.strip() if url and url.strip() else None


def get_active_redis_url() -> str:
    """Return active Redis URL."""
    return _RUNTIME_REDIS_URL or get_settings().redis_url


def get_redis_client(url: str | None = None, *, socket_timeout: float = 3.0) -> aioredis.Redis:
    """Create an async Redis client bound to the active Redis URL."""
    target = url or get_active_redis_url()
    return aioredis.from_url(
        target,
        encoding="utf-8",
        decode_responses=True,
        socket_connect_timeout=socket_timeout,
        socket_timeout=socket_timeout,
    )


async def ping_redis(url: str | None = None, *, timeout: float = 2.0) -> dict[str, Any]:
    """Check Redis server reachability and round-trip latency."""
    target = url or get_active_redis_url()
    client = get_redis_client(target, socket_timeout=timeout)
    started = time.perf_counter()
    try:
        pong = await client.ping()
        latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
        return {"connected": bool(pong), "url": target, "latency_ms": latency_ms}
    except Exception as exc:
        return {"connected": False, "url": target, "latency_ms": None, "error": str(exc)}
    finally:
        await client.aclose()
