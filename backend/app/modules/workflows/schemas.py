"""Pydantic schemas for workflow definitions, runs, steps, approvals, and events."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class WorkflowDefinitionCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    definition: dict[str, Any]


class WorkflowDefinitionOut(BaseModel):
    id: UUID
    name: str
    version: int
    definition: dict[str, Any]
    status: str
    created_at: datetime


class WorkflowRunStartRequest(BaseModel):
    workflow_definition_id: UUID
    channel_id: UUID | None = None
    content_job_id: UUID | None = None
    context: dict[str, Any] = Field(default_factory=dict)


class ResolveApprovalRequest(BaseModel):
    approved: bool
    notes: str = Field(default="", max_length=500)


class WorkflowStepOut(BaseModel):
    id: UUID
    step_key: str
    step_type: str
    agent_id: str | None
    queue_class: str
    depends_on: list[Any]
    condition: str | None
    status: str
    attempt_number: int
    max_attempts: int
    worker_id: str | None
    output_reference: dict[str, Any]
    error: dict[str, Any]
    started_at: datetime | None
    completed_at: datetime | None


class WorkflowRunOut(BaseModel):
    id: UUID
    workspace_id: UUID
    channel_id: UUID | None
    workflow_definition_id: UUID
    content_job_id: UUID | None
    status: str
    current_step: str | None
    context: dict[str, Any]
    correlation_id: str
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    steps: list[WorkflowStepOut] = Field(default_factory=list)


class WorkflowEventOut(BaseModel):
    id: UUID
    workflow_run_id: UUID
    workflow_step_id: UUID | None
    event_type: str
    payload: dict[str, Any]
    created_at: datetime
