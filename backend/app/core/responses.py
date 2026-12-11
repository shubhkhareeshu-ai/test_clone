"""Standard API response envelopes and request-ID tracking."""

from contextvars import ContextVar
from typing import Any
from uuid import uuid4

from fastapi import Request
from pydantic import BaseModel

request_id_ctx: ContextVar[str] = ContextVar("request_id", default="")


def get_request_id() -> str:
    """Return current request correlation ID or generate one."""
    val = request_id_ctx.get()
    return val if val else str(uuid4())


class ResponseMeta(BaseModel):
    request_id: str


class ApiSuccess(BaseModel):
    success: bool = True
    data: Any
    meta: ResponseMeta


def success_response(data: Any) -> dict[str, Any]:
    """Build standard success response envelope."""
    return {
        "success": True,
        "data": data,
        "meta": {"request_id": get_request_id()},
    }


def error_response(code: str, message: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
    """Build standard error response envelope."""
    return {
        "success": False,
        "error": {
            "code": code,
            "message": message,
            "details": details or {},
        },
        "meta": {"request_id": get_request_id()},
    }


async def correlation_id_middleware(request: Request, call_next):
    """Attach a correlation ID to each request context and response header."""
    req_id = request.headers.get("X-Request-ID") or str(uuid4())
    token = request_id_ctx.set(req_id)
    try:
        response = await call_next(request)
        response.headers["X-Request-ID"] = req_id
        return response
    finally:
        request_id_ctx.reset(token)
