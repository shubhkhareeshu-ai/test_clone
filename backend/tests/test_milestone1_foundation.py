"""Milestone 1 Foundation verification tests."""

import subprocess
import sys
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import WorkspaceRole
from app.core.security import CredentialCipher
from app.integrations.base import LLMRequest
from app.integrations.llm.providers import StubLLMProvider
from app.modules.channels.models import ConnectedAccount
from app.modules.providers.schemas import ProviderRegistry
from app.modules.users.models import User, Workspace, WorkspaceMember


async def _register_and_auth(client, email: str = "owner@example.com") -> dict:
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Studio Owner",
            "workspace_name": "Main Studio",
        },
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["success"] is True
    assert "request_id" in body["meta"]
    return body["data"]


async def test_health_and_auth_refresh_rotation(client):
    health = await client.get("/health")
    assert health.status_code == 200
    assert health.json()["data"]["status"] == "ok"

    auth = await _register_and_auth(client)
    access = auth["access_token"]
    refresh_1 = auth["refresh_token"]

    me = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access}"})
    assert me.status_code == 200
    assert me.json()["data"]["user"]["email"] == "owner@example.com"

    # Refresh token rotation should issue a new token and revoke the old one.
    rotated = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_1})
    assert rotated.status_code == 200
    refresh_2 = rotated.json()["data"]["refresh_token"]
    assert refresh_2 != refresh_1

    reuse_old = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_1})
    assert reuse_old.status_code == 401

    logout = await client.post("/api/v1/auth/logout", json={"refresh_token": refresh_2})
    assert logout.status_code == 200
    after_logout = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_2})
    assert after_logout.status_code == 401


async def test_workspace_rbac_and_isolation(client, db_session: AsyncSession):
    owner = await _register_and_auth(client, "owner2@example.com")
    viewer_auth = await _register_and_auth(client, "viewer@example.com")
    owner_ws_id = owner["workspaces"][0]["id"]

    # Viewer cannot access Owner's workspace before membership.
    denied = await client.get(
        "/api/v1/channels",
        headers={
            "Authorization": f"Bearer {viewer_auth['access_token']}",
            "X-Workspace-ID": owner_ws_id,
        },
    )
    assert denied.status_code == 403

    # Add viewer as VIEWER to Owner's workspace.
    viewer_user = await db_session.scalar(select(User).where(User.email == "viewer@example.com"))
    owner_ws = await db_session.scalar(select(Workspace).where(Workspace.owner_user_id != viewer_user.id))
    db_session.add(
        WorkspaceMember(
            workspace_id=owner_ws.id,
            user_id=viewer_user.id,
            role=WorkspaceRole.VIEWER.value,
        )
    )
    await db_session.commit()

    # Viewer can read channels, but cannot create a channel.
    can_read = await client.get(
        "/api/v1/channels",
        headers={
            "Authorization": f"Bearer {viewer_auth['access_token']}",
            "X-Workspace-ID": owner_ws_id,
        },
    )
    assert can_read.status_code == 200

    cannot_write = await client.post(
        "/api/v1/channels",
        headers={
            "Authorization": f"Bearer {viewer_auth['access_token']}",
            "X-Workspace-ID": owner_ws_id,
        },
        json={"name": "Blocked Channel", "current_genre": "Finance"},
    )
    assert cannot_write.status_code == 403


async def test_channel_brand_dna_genre_switch_and_encrypted_account(client, db_session: AsyncSession):
    auth = await _register_and_auth(client, "creator@example.com")
    headers = {
        "Authorization": f"Bearer {auth['access_token']}",
        "X-Workspace-ID": auth["workspaces"][0]["id"],
    }

    # Create channel -> auto-creates Brand DNA v1.
    create_resp = await client.post(
        "/api/v1/channels",
        headers=headers,
        json={
            "name": "Deep Tech India",
            "current_genre": "AI & Semiconductors",
            "approval_policies": {
                "longform_5m": "approval_required",
                "derived_short": "autopilot",
                "standalone_short": "autopilot",
            },
        },
    )
    assert create_resp.status_code == 201, create_resp.text
    channel = create_resp.json()["data"]
    channel_id = channel["id"]

    dna_v1 = await client.get(f"/api/v1/channels/{channel_id}/brand-dna", headers=headers)
    assert dna_v1.status_code == 200
    assert dna_v1.json()["data"]["version_number"] == 1
    assert dna_v1.json()["data"]["genre_topic"] == "AI & Semiconductors"

    # Mid-flight genre switch -> creates v2 while preserving v1.
    switched = await client.post(
        f"/api/v1/channels/{channel_id}/genre-switch",
        headers=headers,
        json={"new_genre": "Space & Robotics", "retain_style_memory": True},
    )
    assert switched.status_code == 201
    assert switched.json()["data"]["version_number"] == 2
    assert switched.json()["data"]["genre_topic"] == "Space & Robotics"

    history = await client.get(f"/api/v1/channels/{channel_id}/brand-dna/versions", headers=headers)
    assert len(history.json()["data"]) == 2

    # Connect YouTube account -> verify AES-256-GCM encrypted at rest & never returned raw.
    connect_resp = await client.post(
        "/api/v1/accounts/connect",
        headers=headers,
        json={
            "channel_id": channel_id,
            "platform": "youtube",
            "external_account_id": "UC_TEST_123",
            "display_name": "Deep Tech YT",
            "access_token": "ya29.super-secret-oauth-token",
            "refresh_token": "1//refresh-secret",
        },
    )
    assert connect_resp.status_code == 201
    acc_data = connect_resp.json()["data"]
    assert "encrypted_credentials" not in acc_data
    assert "access_token" not in acc_data

    db_acc = await db_session.scalar(select(ConnectedAccount))
    assert b"ya29.super-secret-oauth-token" not in db_acc.encrypted_credentials
    decrypted = CredentialCipher().decrypt(db_acc.encrypted_credentials)
    assert "ya29.super-secret-oauth-token" in decrypted


async def test_providers_endpoint_and_runtime_registry(client):
    auth = await _register_and_auth(client, "ops@example.com")
    headers = {
        "Authorization": f"Bearer {auth['access_token']}",
        "X-Workspace-ID": auth["workspaces"][0]["id"],
    }

    providers = await client.get("/api/v1/providers", headers=headers)
    assert providers.status_code == 200
    items = providers.json()["data"]
    assert len(items) >= 5

    toggled = await client.patch(
        "/api/v1/providers/openai_fallback/toggle",
        headers=headers,
        json={"is_enabled": False},
    )
    assert toggled.status_code == 200
    assert toggled.json()["data"]["is_enabled"] is False

    # Verify pluggable adapter swapping at runtime.
    registry = ProviderRegistry()
    registry.register("llm", "primary", StubLLMProvider("gemini_stub", "gemini-2.5-flash"))
    registry.register("llm", "fallback", StubLLMProvider("openai_stub", "gpt-4o-mini"))
    res = await registry.get("llm", "fallback").generate(LLMRequest(prompt="Test prompt"))
    assert "openai_stub" in res.text


def test_alembic_migrations_apply_cleanly(tmp_path):
    backend_dir = Path(__file__).resolve().parents[1]
    mig_db = tmp_path / "alembic_check.db"
    env = {
        **dict(subprocess.os.environ),
        "DATABASE_URL": f"sqlite+aiosqlite:///{mig_db}",
    }
    proc = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=str(backend_dir),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
