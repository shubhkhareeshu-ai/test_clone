"""Safe Windows/POSIX Docker Desktop orchestration and live Postgres/Redis/MinIO health checks."""

import asyncio
import json
import os
import shutil
import sys
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any
from urllib.parse import urlparse, urlunparse
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.database import (
    AsyncSessionLocal,
    get_active_database_url,
    switch_database_url,
    verify_database_connection,
)
from app.core.exceptions import AppError
from app.integrations.cache.redis_client import get_active_redis_url, ping_redis, set_runtime_redis_url
from app.integrations.storage.providers import (
    check_minio_health,
    get_active_storage_mode,
    set_runtime_storage,
)
from app.modules.providers.service import ensure_default_providers
from app.modules.users.models import RefreshToken, User, Workspace, WorkspaceMember

DEFAULT_DOCKER_POSTGRES_URL = "postgresql+psycopg://studio:studio_password@localhost:5433/media_studio"
DEFAULT_DOCKER_REDIS_URL = "redis://localhost:6379/0"
DEFAULT_DOCKER_MINIO_URL = "http://localhost:9000"
DEFAULT_LOCAL_SQLITE_URL = "sqlite+aiosqlite:///./media_studio_dev.db"
TARGET_SERVICES = ("postgres", "redis", "minio")


def find_repo_root(start: Path | None = None) -> Path | None:
    """Locate repository root directory containing docker-compose.yml."""
    cur = (start or Path(__file__)).resolve()
    for parent in (cur, *cur.parents):
        if (parent / "docker-compose.yml").is_file():
            return parent
    return None


def mask_connection_url(url: str) -> str:
    """Mask embedded password before returning a connection URL to UI clients."""
    try:
        parsed = urlparse(url)
        if parsed.password:
            user = parsed.username or ""
            host = parsed.hostname or ""
            port = f":{parsed.port}" if parsed.port else ""
            netloc = f"{user}:***@{host}{port}" if user else f"***@{host}{port}"
            return urlunparse(parsed._replace(netloc=netloc))
    except Exception:
        pass
    return url


def upsert_root_env(updates: dict[str, str], repo_root: Path | None = None) -> Path | None:
    """Create or update key=value pairs in root .env while preserving unrelated entries."""
    root = repo_root or find_repo_root()
    if root is None:
        return None
    env_path = root / ".env"
    example_path = root / ".env.example"
    if env_path.is_file():
        lines = env_path.read_text(encoding="utf-8").splitlines()
    elif example_path.is_file():
        lines = example_path.read_text(encoding="utf-8").splitlines()
    else:
        lines = []

    pending = dict(updates)
    new_lines: list[str] = []
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in line:
            new_lines.append(line)
            continue
        key = line.split("=", 1)[0].strip()
        if key in pending:
            new_lines.append(f"{key}={pending.pop(key)}")
        else:
            new_lines.append(line)

    for key, value in pending.items():
        new_lines.append(f"{key}={value}")

    env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    return env_path


def _windows_registry_path() -> str:
    """Read live Windows Machine + User PATH from registry so newly installed tools are detected."""
    if sys.platform != "win32":
        return ""
    try:
        import winreg

        entries: list[str] = []
        for root, subkey in (
            (winreg.HKEY_CURRENT_USER, r"Environment"),
            (
                winreg.HKEY_LOCAL_MACHINE,
                r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment",
            ),
        ):
            try:
                with winreg.OpenKey(root, subkey) as key:
                    val, _ = winreg.QueryValueEx(key, "Path")
                    if isinstance(val, str) and val:
                        entries.append(os.path.expandvars(val))
            except OSError:
                continue
        return os.pathsep.join(entries)
    except Exception:
        return ""


def _find_docker_bin() -> str | None:
    """Locate docker CLI on PATH, Windows registry PATH, or standard Docker Desktop paths."""
    found = shutil.which("docker")
    if found:
        return found

    local_programs = Path.home() / "AppData" / "Local" / "Programs"
    for candidate in (
        Path(r"C:\Program Files\Docker\Docker\resources\bin\docker.exe"),
        local_programs / "DockerDesktop" / "resources" / "bin" / "docker.exe",
        local_programs / "Docker" / "Docker" / "resources" / "bin" / "docker.exe",
    ):
        if candidate.is_file():
            return str(candidate)

    reg_path = _windows_registry_path()
    if reg_path:
        return shutil.which("docker", path=reg_path)
    return None


async def _run_docker_exec(
    args: list[str],
    *,
    cwd: Path | None = None,
    timeout: float = 30.0,
) -> tuple[int, str, str]:
    docker_bin = _find_docker_bin()
    if not docker_bin:
        raise AppError(
            "DOCKER_NOT_INSTALLED",
            "Docker CLI was not found on PATH. Install & open Docker Desktop on Windows first.",
            status_code=400,
        )
    env = os.environ.copy()
    bin_dir = str(Path(docker_bin).parent)
    if bin_dir not in env.get("PATH", ""):
        env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"

    proc = await asyncio.create_subprocess_exec(
        docker_bin,
        *args,
        cwd=str(cwd) if cwd else None,
        env=env,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout_b, stderr_b = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except TimeoutError as exc:
        proc.kill()
        await proc.wait()
        raise AppError(
            "DOCKER_COMMAND_TIMEOUT",
            f"Docker command timed out after {int(timeout)}s.",
            status_code=504,
        ) from exc
    return (
        proc.returncode or 0,
        stdout_b.decode("utf-8", errors="replace").strip(),
        stderr_b.decode("utf-8", errors="replace").strip(),
    )


def _parse_compose_ps(raw: str) -> dict[str, dict[str, Any]]:
    containers: dict[str, dict[str, Any]] = {}
    if not raw.strip():
        return containers

    records: list[dict[str, Any]] = []
    text = raw.strip()
    if text.startswith("["):
        try:
            loaded = json.loads(text)
            if isinstance(loaded, list):
                records = [r for r in loaded if isinstance(r, dict)]
        except json.JSONDecodeError:
            records = []
    else:
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                item = json.loads(line)
                if isinstance(item, dict):
                    records.append(item)
            except json.JSONDecodeError:
                continue

    for rec in records:
        service = str(rec.get("Service") or rec.get("Name") or "").lower()
        if not service:
            continue
        containers[service] = {
            "name": rec.get("Name") or service,
            "state": str(rec.get("State") or "unknown").lower(),
            "health": str(rec.get("Health") or "").lower() or None,
            "status": rec.get("Status") or "",
        }
    return containers


async def inspect_docker_state(
    repo_root: Path | None = None,
    *,
    runner: Callable[..., Awaitable[tuple[int, str, str]]] | None = None,
) -> dict[str, Any]:
    """Inspect whether Docker Desktop CLI/daemon is running and check compose container states."""
    exec_fn = runner or _run_docker_exec
    root = repo_root or find_repo_root()
    compose_file = (root / "docker-compose.yml") if root else None

    docker_bin = _find_docker_bin()
    if not docker_bin and runner is None:
        return {
            "cli_installed": False,
            "daemon_running": False,
            "server_version": None,
            "compose_file_found": bool(compose_file and compose_file.is_file()),
            "containers": {},
            "error": "Docker Desktop is not installed (docker CLI not found on PATH).",
        }

    try:
        rc, out, err = await exec_fn(["info", "--format", "{{.ServerVersion}}"], timeout=10.0)
    except AppError as exc:
        return {
            "cli_installed": exc.code != "DOCKER_NOT_INSTALLED",
            "daemon_running": False,
            "server_version": None,
            "compose_file_found": bool(compose_file and compose_file.is_file()),
            "containers": {},
            "error": exc.message,
        }

    if rc != 0:
        return {
            "cli_installed": True,
            "daemon_running": False,
            "server_version": None,
            "compose_file_found": bool(compose_file and compose_file.is_file()),
            "containers": {},
            "error": err or "Docker Desktop is installed but the engine is not running.",
        }

    containers: dict[str, dict[str, Any]] = {}
    if compose_file and compose_file.is_file():
        ps_rc, ps_out, _ = await exec_fn(
            ["compose", "-f", str(compose_file), "ps", "--format", "json"],
            cwd=root,
            timeout=15.0,
        )
        if ps_rc == 0:
            containers = _parse_compose_ps(ps_out)

    return {
        "cli_installed": True,
        "daemon_running": True,
        "server_version": out.strip() or "running",
        "compose_file_found": bool(compose_file and compose_file.is_file()),
        "containers": containers,
        "error": None,
    }


async def get_infrastructure_status(
    *,
    repo_root: Path | None = None,
    runner: Callable[..., Awaitable[tuple[int, str, str]]] | None = None,
) -> dict[str, Any]:
    """Return unified status for Docker Desktop, PostgreSQL/SQLite, Redis, and MinIO/Local storage."""
    settings = get_settings()
    active_db_url = get_active_database_url()
    active_redis_url = get_active_redis_url()
    active_storage_mode = get_active_storage_mode()

    docker_state, db_health, redis_health, minio_health = await asyncio.gather(
        inspect_docker_state(repo_root=repo_root, runner=runner),
        verify_database_connection(active_db_url),
        ping_redis(active_redis_url, timeout=0.6),
        check_minio_health(timeout=0.6),
    )

    return {
        "docker": docker_state,
        "database": {
            "mode": "sqlite" if active_db_url.startswith("sqlite") else "postgresql",
            "url_masked": mask_connection_url(active_db_url),
            "connected": bool(db_health.get("connected")),
            "dialect": db_health.get("dialect"),
            "error": db_health.get("error"),
        },
        "redis": {
            "connected": bool(redis_health.get("connected")),
            "url_masked": mask_connection_url(active_redis_url),
            "latency_ms": redis_health.get("latency_ms"),
            "error": redis_health.get("error"),
        },
        "storage": {
            "mode": active_storage_mode,
            "endpoint_url": minio_health.get("endpoint_url") or settings.storage_endpoint_url,
            "bucket": minio_health.get("bucket") or settings.storage_bucket,
            "minio_connected": bool(minio_health.get("connected")),
            "error": minio_health.get("error"),
        },
    }


async def _capture_session_snapshot(
    old_db: AsyncSession,
    *,
    user_id: UUID,
    workspace_id: UUID,
) -> dict[str, Any]:
    user = await old_db.scalar(select(User).where(User.id == user_id))
    workspace = await old_db.scalar(select(Workspace).where(Workspace.id == workspace_id))
    member = await old_db.scalar(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == user_id,
        )
    )
    tokens = list(
        (
            await old_db.scalars(
                select(RefreshToken).where(
                    RefreshToken.user_id == user_id,
                    RefreshToken.revoked_at.is_(None),
                )
            )
        ).all()
    )
    return {
        "user": (
            {
                "id": user.id,
                "email": user.email,
                "full_name": user.full_name,
                "password_hash": user.password_hash,
                "status": user.status,
                "created_at": user.created_at,
            }
            if user
            else None
        ),
        "workspace": (
            {
                "id": workspace.id,
                "owner_user_id": workspace.owner_user_id,
                "name": workspace.name,
                "status": workspace.status,
                "created_at": workspace.created_at,
            }
            if workspace
            else None
        ),
        "member": (
            {
                "id": member.id,
                "workspace_id": member.workspace_id,
                "user_id": member.user_id,
                "role": member.role,
                "created_at": member.created_at,
            }
            if member
            else None
        ),
        "tokens": [
            {
                "id": t.id,
                "user_id": t.user_id,
                "token_hash": t.token_hash,
                "expires_at": t.expires_at,
                "revoked_at": t.revoked_at,
                "created_at": t.created_at,
            }
            for t in tokens
        ],
    }


async def _restore_session_snapshot(snapshot: dict[str, Any]) -> bool:
    u_data = snapshot.get("user")
    w_data = snapshot.get("workspace")
    m_data = snapshot.get("member")
    if not u_data or not w_data or not m_data:
        return False

    async with AsyncSessionLocal() as target_db:
        existing_user = await target_db.scalar(
            select(User).where(or_(User.id == u_data["id"], User.email == u_data["email"]))
        )
        if not existing_user:
            existing_user = User(**u_data)
            target_db.add(existing_user)
            await target_db.flush()

        target_user_id = existing_user.id
        existing_ws = await target_db.scalar(select(Workspace).where(Workspace.id == w_data["id"]))
        if not existing_ws:
            ws_payload = dict(w_data)
            ws_payload["owner_user_id"] = target_user_id
            existing_ws = Workspace(**ws_payload)
            target_db.add(existing_ws)
            await target_db.flush()

        existing_mem = await target_db.scalar(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == existing_ws.id,
                WorkspaceMember.user_id == target_user_id,
            )
        )
        if not existing_mem:
            mem_payload = dict(m_data)
            mem_payload["workspace_id"] = existing_ws.id
            mem_payload["user_id"] = target_user_id
            target_db.add(WorkspaceMember(**mem_payload))

        for t_data in snapshot.get("tokens", []):
            existing_tok = await target_db.scalar(
                select(RefreshToken).where(RefreshToken.token_hash == t_data["token_hash"])
            )
            if not existing_tok:
                tok_payload = dict(t_data)
                tok_payload["user_id"] = target_user_id
                target_db.add(RefreshToken(**tok_payload))

        await target_db.commit()
        await ensure_default_providers(target_db)
    return True


async def _wait_for_services_ready(
    postgres_url: str,
    redis_url: str,
    minio_url: str,
    *,
    timeout_sec: float = 45.0,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    deadline = time.monotonic() + timeout_sec
    last_pg: dict[str, Any] = {"connected": False}
    last_redis: dict[str, Any] = {"connected": False}
    last_minio: dict[str, Any] = {"connected": False}

    while time.monotonic() < deadline:
        last_pg, last_redis, last_minio = await asyncio.gather(
            verify_database_connection(postgres_url),
            ping_redis(redis_url, timeout=1.5),
            check_minio_health(endpoint_url=minio_url, ensure_bucket=True, timeout=2.0),
        )
        if last_pg["connected"] and last_redis["connected"] and last_minio["connected"]:
            return last_pg, last_redis, last_minio
        await asyncio.sleep(1.5)

    return last_pg, last_redis, last_minio


async def connect_docker_services(
    old_db: AsyncSession,
    *,
    user_id: UUID,
    workspace_id: UUID,
    postgres_url: str = DEFAULT_DOCKER_POSTGRES_URL,
    redis_url: str = DEFAULT_DOCKER_REDIS_URL,
    storage_endpoint_url: str = DEFAULT_DOCKER_MINIO_URL,
    repo_root: Path | None = None,
    runner: Callable[..., Awaitable[tuple[int, str, str]]] | None = None,
    apply_migrations: bool = True,
) -> dict[str, Any]:
    """Start postgres/redis/minio via Docker Compose, apply Alembic migrations, and switch runtime."""
    exec_fn = runner or _run_docker_exec
    root = repo_root or find_repo_root()
    compose_file = (root / "docker-compose.yml") if root else None
    if not compose_file or not compose_file.is_file():
        raise AppError("COMPOSE_FILE_MISSING", "docker-compose.yml was not found.", status_code=404)

    docker_state = await inspect_docker_state(repo_root=root, runner=exec_fn)
    if not docker_state["cli_installed"]:
        raise AppError(
            "DOCKER_NOT_INSTALLED",
            "Docker Desktop is not installed on this PC. Install Docker Desktop first.",
            status_code=400,
        )
    if not docker_state["daemon_running"]:
        raise AppError(
            "DOCKER_DAEMON_NOT_RUNNING",
            "Docker Desktop is not running. Open Docker Desktop on Windows and click Retry.",
            status_code=400,
        )

    snapshot = await _capture_session_snapshot(old_db, user_id=user_id, workspace_id=workspace_id)

    rc, _, err = await exec_fn(
        ["compose", "-f", str(compose_file), "up", "-d", *TARGET_SERVICES],
        cwd=root,
        timeout=600.0,
    )
    if rc != 0:
        raise AppError(
            "DOCKER_COMPOSE_UP_FAILED",
            f"Failed to start Docker services: {err or 'docker compose up exited non-zero.'}",
            status_code=500,
        )

    pg_res, redis_res, minio_res = await _wait_for_services_ready(
        postgres_url, redis_url, storage_endpoint_url
    )
    if not pg_res.get("connected"):
        raise AppError(
            "POSTGRES_UNREACHABLE",
            f"PostgreSQL container started but is not ready: {pg_res.get('error')}",
            status_code=503,
        )

    db_switch = await switch_database_url(postgres_url, apply_migrations=apply_migrations)
    session_preserved = await _restore_session_snapshot(snapshot)

    set_runtime_redis_url(redis_url)
    set_runtime_storage("minio" if minio_res.get("connected") else "local", storage_endpoint_url)
    os.environ["REDIS_URL"] = redis_url
    os.environ["STORAGE_ENDPOINT_URL"] = storage_endpoint_url
    os.environ["STORAGE_MODE"] = "minio" if minio_res.get("connected") else "local"

    upsert_root_env(
        {
            "DATABASE_URL": postgres_url,
            "REDIS_URL": redis_url,
            "STORAGE_ENDPOINT_URL": storage_endpoint_url,
            "STORAGE_MODE": os.environ["STORAGE_MODE"],
        },
        repo_root=root,
    )
    get_settings.cache_clear()

    status_report = await get_infrastructure_status(repo_root=root, runner=exec_fn)
    return {
        "connected": True,
        "migrations_applied": db_switch.get("migrations_applied", False),
        "session_preserved": session_preserved,
        "redis_ready": bool(redis_res.get("connected")),
        "minio_ready": bool(minio_res.get("connected")),
        "status": status_report,
    }


async def switch_to_local_mode(
    old_db: AsyncSession,
    *,
    user_id: UUID,
    workspace_id: UUID,
    stop_containers: bool = False,
    repo_root: Path | None = None,
    runner: Callable[..., Awaitable[tuple[int, str, str]]] | None = None,
) -> dict[str, Any]:
    """Switch active runtime cleanly back to local SQLite + LocalFileStorageProvider."""
    root = repo_root or find_repo_root()
    snapshot = await _capture_session_snapshot(old_db, user_id=user_id, workspace_id=workspace_id)

    await switch_database_url(DEFAULT_LOCAL_SQLITE_URL, apply_migrations=False)
    await _restore_session_snapshot(snapshot)

    set_runtime_redis_url(None)
    set_runtime_storage("local", None)
    os.environ["STORAGE_MODE"] = "local"
    upsert_root_env(
        {
            "DATABASE_URL": DEFAULT_LOCAL_SQLITE_URL,
            "STORAGE_MODE": "local",
        },
        repo_root=root,
    )
    get_settings.cache_clear()

    if stop_containers:
        compose_file = (root / "docker-compose.yml") if root else None
        if compose_file and compose_file.is_file():
            exec_fn = runner or _run_docker_exec
            try:
                await exec_fn(
                    ["compose", "-f", str(compose_file), "stop", *TARGET_SERVICES],
                    cwd=root,
                    timeout=30.0,
                )
            except AppError:
                pass

    status_report = await get_infrastructure_status(repo_root=root, runner=runner)
    return {"local_mode": True, "status": status_report}
