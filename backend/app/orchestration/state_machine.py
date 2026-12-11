"""Durable workflow state machine and retry classification rules."""

from datetime import UTC, datetime, timedelta
from enum import StrEnum

from app.core.exceptions import AppError


class WorkflowStatus(StrEnum):
    PENDING = "PENDING"
    READY = "READY"
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    RETRY_WAIT = "RETRY_WAIT"
    BLOCKED = "BLOCKED"
    PAUSED = "PAUSED"
    CANCELLED = "CANCELLED"
    SKIPPED = "SKIPPED"


TERMINAL_STATES = {
    WorkflowStatus.SUCCEEDED.value,
    WorkflowStatus.FAILED.value,
    WorkflowStatus.CANCELLED.value,
    WorkflowStatus.SKIPPED.value,
}

ALLOWED_STEP_TRANSITIONS: dict[str, set[str]] = {
    WorkflowStatus.PENDING.value: {
        WorkflowStatus.READY.value,
        WorkflowStatus.BLOCKED.value,
        WorkflowStatus.SKIPPED.value,
        WorkflowStatus.PAUSED.value,
        WorkflowStatus.CANCELLED.value,
    },
    WorkflowStatus.READY.value: {
        WorkflowStatus.RUNNING.value,
        WorkflowStatus.BLOCKED.value,
        WorkflowStatus.PAUSED.value,
        WorkflowStatus.CANCELLED.value,
        WorkflowStatus.SKIPPED.value,
    },
    WorkflowStatus.RUNNING.value: {
        WorkflowStatus.SUCCEEDED.value,
        WorkflowStatus.RETRY_WAIT.value,
        WorkflowStatus.FAILED.value,
        WorkflowStatus.BLOCKED.value,
        WorkflowStatus.READY.value,  # lease expiration recovery
        WorkflowStatus.CANCELLED.value,
    },
    WorkflowStatus.RETRY_WAIT.value: {
        WorkflowStatus.READY.value,
        WorkflowStatus.PAUSED.value,
        WorkflowStatus.CANCELLED.value,
        WorkflowStatus.FAILED.value,
    },
    WorkflowStatus.BLOCKED.value: {
        WorkflowStatus.READY.value,
        WorkflowStatus.SUCCEEDED.value,
        WorkflowStatus.FAILED.value,
        WorkflowStatus.CANCELLED.value,
    },
    WorkflowStatus.PAUSED.value: {
        WorkflowStatus.READY.value,
        WorkflowStatus.CANCELLED.value,
    },
    WorkflowStatus.SUCCEEDED.value: set(),
    WorkflowStatus.FAILED.value: {WorkflowStatus.READY.value},  # manual retry from failed step
    WorkflowStatus.CANCELLED.value: set(),
    WorkflowStatus.SKIPPED.value: set(),
}


def validate_step_transition(current: str, target: str) -> None:
    """Validate state transition against the durable workflow state machine."""
    allowed = ALLOWED_STEP_TRANSITIONS.get(current, set())
    if target not in allowed:
        raise AppError(
            "INVALID_STATE_TRANSITION",
            f"Cannot transition workflow step from '{current}' to '{target}'.",
            status_code=409,
        )


class ErrorCategory(StrEnum):
    NETWORK_TIMEOUT = "network_timeout"
    HTTP_429 = "http_429"
    HTTP_5XX = "http_5xx"
    INVALID_INPUT = "invalid_input"
    PERMISSION_DENIED = "permission_denied"
    QUOTA_EXHAUSTED = "quota_exhausted"
    INVALID_MEDIA = "invalid_media"
    APPROVAL_REQUIRED = "approval_required"
    UNKNOWN = "unknown"


NON_RETRYABLE_ERRORS = {
    ErrorCategory.INVALID_INPUT.value,
    ErrorCategory.PERMISSION_DENIED.value,
}


def classify_failure_outcome(
    *,
    error_category: str,
    attempt_number: int,
    max_attempts: int,
    retry_after_seconds: int | None = None,
) -> tuple[str, datetime | None]:
    """Return (target_status, next_retry_at) per TECH_ARCHITECTURE Section 6.7."""
    if error_category == ErrorCategory.APPROVAL_REQUIRED.value:
        return WorkflowStatus.BLOCKED.value, None
    if error_category == ErrorCategory.PERMISSION_DENIED.value:
        return WorkflowStatus.BLOCKED.value, None
    if error_category in NON_RETRYABLE_ERRORS:
        return WorkflowStatus.FAILED.value, None
    if error_category == ErrorCategory.QUOTA_EXHAUSTED.value:
        delay = retry_after_seconds if retry_after_seconds is not None else 300
        return WorkflowStatus.RETRY_WAIT.value, datetime.now(UTC) + timedelta(seconds=delay)
    if attempt_number >= max_attempts:
        return WorkflowStatus.FAILED.value, None

    if retry_after_seconds is not None:
        delay = retry_after_seconds
    else:
        delay = min(600, 15 * (2 ** max(0, attempt_number - 1)))
    return WorkflowStatus.RETRY_WAIT.value, datetime.now(UTC) + timedelta(seconds=delay)
