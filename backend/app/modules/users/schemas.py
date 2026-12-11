"""Pydantic schemas for authentication, users, and workspaces."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(default="", max_length=120)
    workspace_name: str = Field(default="My Media Studio", min_length=2, max_length=120)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=10)


class LogoutRequest(BaseModel):
    refresh_token: str = Field(min_length=10)


class WorkspaceCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)


class UserOut(BaseModel):
    id: UUID
    email: str
    full_name: str
    status: str
    created_at: datetime


class WorkspaceOut(BaseModel):
    id: UUID
    name: str
    role: str
    status: str
    created_at: datetime


class AuthTokensOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in_seconds: int
    user: UserOut
    workspaces: list[WorkspaceOut]
