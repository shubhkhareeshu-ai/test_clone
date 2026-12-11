"""Tests for Postgres hot-switch, Redis health, MinIO SigV4 adapter, and Docker connect flow."""

import os
from pathlib import Path

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core import database as db_module
from app.integrations.base import StorageProvider
from app.integrations.cache import redis_client
from app.integrations.storage.providers import (
    LocalFileStorageProvider,
    MinIOStorageProvider,
    get_storage_provider,
    set_runtime_storage,
)
from app.modules.infrastructure import service as infra_service
from app.modules.users.models import User


async def _register_and_auth(client: AsyncClient, email: str) -> dict[str, str]:
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword!123",
            "full_name": "Infra Operator",
            "workspace_name": "Infra Studio",
        },
    )
    assert reg.status_code == 201
    token = reg.json()["data"]["access_token"]
    return {"Authorization": f"Bearer {token}"}


async def test_minio_adapter_sigv4_and_runtime_storage_switch() -> None:
    minio = MinIOStorageProvider(
        endpoint_url="http://localhost:9000",
        access_key="minioadmin",
        secret_key="minioadmin",
        bucket="media-studio",
    )
    assert isinstance(minio, StorageProvider)

    presigned = await minio.get_presigned_url("renders/demo.mp4", expires_in_sec=300)
    assert "http://localhost:9000/media-studio/renders/demo.mp4" in presigned
    assert "X-Amz-Algorithm=AWS4-HMAC-SHA256" in presigned
    assert "X-Amz-Signature=" in presigned

    try:
        set_runtime_storage("minio", "http://localhost:9000")
        assert isinstance(get_storage_provider(), MinIOStorageProvider)
        set_runtime_storage("local", None)
        assert isinstance(get_storage_provider(), LocalFileStorageProvider)
    finally:
        set_runtime_storage(None, None)


async def test_infrastructure_status_and_docker_unavailable_alert(
    client: AsyncClient, monkeypatch
) -> None:
    headers = await _register_and_auth(client, "infra-check@example.com")

    async def fake_docker_missing(*_args, **_kwargs):
        return {
            "cli_installed": False,
            "daemon_running": False,
            "server_version": None,
            "compose_file_found": True,
            "containers": {},
            "error": "Docker Desktop is not installed.",
        }

    async def fake_ping_redis(*_args, **_kwargs):
        return {"connected": False, "url": "redis://localhost:6379/0", "latency_ms": None, "error": "down"}

    async def fake_minio_health(*_args, **_kwargs):
        return {"connected": False, "endpoint_url": "http://localhost:9000", "bucket": "media-studio"}

    monkeypatch.setattr(infra_service, "inspect_docker_state", fake_docker_missing)
    monkeypatch.setattr(infra_service, "ping_redis", fake_ping_redis)
    monkeypatch.setattr(infra_service, "check_minio_health", fake_minio_health)

    resp = await client.get("/api/v1/infrastructure/status", headers=headers)
    assert resp.status_code == 200
    body = resp.json()["data"]
    assert body["docker"]["cli_installed"] is False
    assert body["database"]["mode"] == "sqlite"
    assert body["redis"]["connected"] is False
    assert body["storage"]["mode"] == "local_storage"

    connect_resp = await client.post("/api/v1/infrastructure/docker/connect", json={}, headers=headers)
    assert connect_resp.status_code == 400
    assert connect_resp.json()["error"]["code"] == "DOCKER_NOT_INSTALLED"


async def test_connect_docker_flow_switches_db_preserves_session_and_writes_env(
    db_session: AsyncSession, tmp_path: Path, monkeypatch
) -> None:
    fake_repo = tmp_path / "repo"
    fake_repo.mkdir()
    (fake_repo / "docker-compose.yml").write_text("services:\n  postgres: {}\n", encoding="utf-8")

    # Seed user + workspace in original session
    from app.modules.users.models import Workspace, WorkspaceMember

    user = User(
        email="session-keep@example.com",
        full_name="Shubh",
        password_hash="hashed",
        status="ACTIVE",
    )
    db_session.add(user)
    await db_session.flush()
    ws = Workspace(owner_user_id=user.id, name="Test Studio", status="ACTIVE")
    db_session.add(ws)
    await db_session.flush()
    db_session.add(WorkspaceMember(workspace_id=ws.id, user_id=user.id, role="OWNER"))
    await db_session.commit()

    commands_run: list[list[str]] = []

    async def fake_runner(args: list[str], **_kwargs):
        commands_run.append(args)
        if args[0] == "info":
            return 0, "27.5.1", ""
        if args[0] == "compose" and args[-1] == "json":
            ps_line = (
                '{"Service":"postgres","Name":"media_studio_postgres",'
                '"State":"running","Health":"healthy"}'
            )
            return 0, ps_line, ""
        return 0, "", ""

    async def fake_ping_redis(*_args, **_kwargs):
        return {"connected": True, "url": "redis://localhost:6379/0", "latency_ms": 1.2}

    async def fake_minio_health(*_args, **_kwargs):
        return {"connected": True, "endpoint_url": "http://localhost:9000", "bucket": "media-studio"}

    target_db_path = tmp_path / "switched_target.db"
    target_url = f"sqlite+aiosqlite:///{target_db_path.as_posix()}"
    local_fallback_url = f"sqlite+aiosqlite:///{(tmp_path / 'local_fallback.db').as_posix()}"

    orig_url = db_module.get_active_database_url()
    monkeypatch.setenv("DATABASE_URL", orig_url)
    monkeypatch.setenv("STORAGE_MODE", "local")
    monkeypatch.setattr(infra_service, "DEFAULT_LOCAL_SQLITE_URL", local_fallback_url)
    monkeypatch.setattr(infra_service, "ping_redis", fake_ping_redis)
    monkeypatch.setattr(infra_service, "check_minio_health", fake_minio_health)

    try:
        res = await infra_service.connect_docker_services(
            db_session,
            user_id=user.id,
            workspace_id=ws.id,
            postgres_url=target_url,
            repo_root=fake_repo,
            runner=fake_runner,
            apply_migrations=False,
        )
        assert res["connected"] is True
        assert res["session_preserved"] is True
        assert res["redis_ready"] is True
        assert res["minio_ready"] is True
        assert any("up" in cmd for cmd in commands_run)

        env_content = (fake_repo / ".env").read_text(encoding="utf-8")
        assert f"DATABASE_URL={target_url}" in env_content
        assert "STORAGE_MODE=minio" in env_content

        async with db_module.AsyncSessionLocal() as new_db:
            copied_user = await new_db.scalar(select(User).where(User.id == user.id))
            assert copied_user is not None
            assert copied_user.email == "session-keep@example.com"

        local_res = await infra_service.switch_to_local_mode(
            db_session,
            user_id=user.id,
            workspace_id=ws.id,
            stop_containers=False,
            repo_root=fake_repo,
            runner=fake_runner,
        )
        assert local_res["local_mode"] is True
    finally:
        set_runtime_storage(None, None)
        redis_client.set_runtime_redis_url(None)
        os.environ.pop("STORAGE_MODE", None)
        os.environ["DATABASE_URL"] = orig_url
        get_settings.cache_clear()
        await db_module.switch_database_url(orig_url, apply_migrations=False)
