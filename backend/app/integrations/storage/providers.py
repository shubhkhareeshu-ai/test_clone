"""Object storage providers (Local filesystem fallback + MinIO / S3-compatible AWS SigV4 adapter)."""

import hashlib
import hmac
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlencode, urlparse

import httpx

from app.config import get_settings


def _sign(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()


def _signing_key(secret_key: str, date_stamp: str, region: str, service: str = "s3") -> bytes:
    k_date = _sign(("AWS4" + secret_key).encode("utf-8"), date_stamp)
    k_region = _sign(k_date, region)
    k_service = _sign(k_region, service)
    return _sign(k_service, "aws4_request")


class LocalFileStorageProvider:
    """Local filesystem S3-compatible mock storage for offline/dev execution."""

    def __init__(
        self,
        *,
        base_dir: str | Path = "./storage_objects",
        provider_id: str = "local_storage",
        signing_secret: str = "local-dev-signing-secret",
    ) -> None:
        self.provider_id = provider_id
        self.base_dir = Path(base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self._signing_secret = signing_secret.encode("utf-8")

    async def put_object(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        safe_rel = Path(key.lstrip("/"))
        target = (self.base_dir / safe_rel).resolve()
        if not str(target).startswith(str(self.base_dir.resolve())):
            raise ValueError("Invalid object storage key path.")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return str(safe_rel).replace("\\", "/")

    async def get_bytes(self, key: str) -> bytes:
        safe_rel = Path(key.lstrip("/"))
        target = (self.base_dir / safe_rel).resolve()
        return target.read_bytes()

    async def get_presigned_url(self, key: str, expires_in_sec: int = 900) -> str:
        exp = int(time.time()) + expires_in_sec
        msg = f"{key}:{exp}".encode()
        sig = hmac.new(self._signing_secret, msg, hashlib.sha256).hexdigest()
        return f"http://localhost:8000/api/v1/storage/signed/{key}?expires={exp}&sig={sig}"


class MinIOStorageProvider:
    """Async S3-compatible object storage adapter for MinIO / AWS S3 / Cloudflare R2."""

    def __init__(
        self,
        *,
        endpoint_url: str = "http://localhost:9000",
        access_key: str = "minioadmin",
        secret_key: str = "minioadmin",
        bucket: str = "media-studio",
        region: str = "us-east-1",
        provider_id: str = "minio_storage",
    ) -> None:
        self.provider_id = provider_id
        self.endpoint_url = endpoint_url.rstrip("/")
        self.access_key = access_key
        self.secret_key = secret_key
        self.bucket = bucket
        self.region = region

    def _canonical_uri(self, key: str | None = None) -> str:
        if key:
            encoded_key = quote(key.lstrip("/"), safe="/")
            return f"/{self.bucket}/{encoded_key}"
        return f"/{self.bucket}"

    def _auth_headers(
        self,
        method: str,
        canonical_uri: str,
        payload: bytes,
        *,
        extra_headers: dict[str, str] | None = None,
    ) -> dict[str, str]:
        now = datetime.now(UTC)
        amz_date = now.strftime("%Y%m%dT%H%M%SZ")
        date_stamp = now.strftime("%Y%m%d")
        payload_hash = hashlib.sha256(payload).hexdigest()
        host = urlparse(self.endpoint_url).netloc

        headers: dict[str, str] = {
            "host": host,
            "x-amz-content-sha256": payload_hash,
            "x-amz-date": amz_date,
        }
        if extra_headers:
            for k, v in extra_headers.items():
                headers[k.lower()] = v

        signed_header_names = sorted(headers.keys())
        canonical_headers = "".join(f"{name}:{headers[name]}\n" for name in signed_header_names)
        signed_headers = ";".join(signed_header_names)

        canonical_request = "\n".join(
            [
                method.upper(),
                canonical_uri,
                "",
                canonical_headers,
                signed_headers,
                payload_hash,
            ]
        )
        scope = f"{date_stamp}/{self.region}/s3/aws4_request"
        string_to_sign = "\n".join(
            [
                "AWS4-HMAC-SHA256",
                amz_date,
                scope,
                hashlib.sha256(canonical_request.encode("utf-8")).hexdigest(),
            ]
        )
        key_bytes = _signing_key(self.secret_key, date_stamp, self.region, "s3")
        signature = hmac.new(key_bytes, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()

        out = dict(extra_headers or {})
        out["x-amz-content-sha256"] = payload_hash
        out["x-amz-date"] = amz_date
        out["Authorization"] = (
            f"AWS4-HMAC-SHA256 Credential={self.access_key}/{scope}, "
            f"SignedHeaders={signed_headers}, Signature={signature}"
        )
        return out

    async def ensure_bucket(self) -> None:
        uri = self._canonical_uri()
        url = f"{self.endpoint_url}{uri}"
        async with httpx.AsyncClient(timeout=5.0) as client:
            head_resp = await client.head(url, headers=self._auth_headers("HEAD", uri, b""))
            if head_resp.status_code == 200:
                return
            if head_resp.status_code in {404, 400}:
                put_resp = await client.put(url, headers=self._auth_headers("PUT", uri, b""))
                if put_resp.status_code not in {200, 204, 409}:
                    put_resp.raise_for_status()
            else:
                head_resp.raise_for_status()

    async def put_object(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        clean_key = key.lstrip("/").replace("\\", "/")
        await self.ensure_bucket()
        uri = self._canonical_uri(clean_key)
        headers = self._auth_headers(
            "PUT",
            uri,
            data,
            extra_headers={"Content-Type": content_type},
        )
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.put(f"{self.endpoint_url}{uri}", content=data, headers=headers)
            resp.raise_for_status()
        return clean_key

    async def get_bytes(self, key: str) -> bytes:
        clean_key = key.lstrip("/").replace("\\", "/")
        uri = self._canonical_uri(clean_key)
        headers = self._auth_headers("GET", uri, b"")
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.get(f"{self.endpoint_url}{uri}", headers=headers)
            resp.raise_for_status()
            return resp.content

    async def get_presigned_url(self, key: str, expires_in_sec: int = 900) -> str:
        clean_key = key.lstrip("/").replace("\\", "/")
        uri = self._canonical_uri(clean_key)
        now = datetime.now(UTC)
        amz_date = now.strftime("%Y%m%dT%H%M%SZ")
        date_stamp = now.strftime("%Y%m%d")
        host = urlparse(self.endpoint_url).netloc
        scope = f"{date_stamp}/{self.region}/s3/aws4_request"

        query_params = {
            "X-Amz-Algorithm": "AWS4-HMAC-SHA256",
            "X-Amz-Credential": f"{self.access_key}/{scope}",
            "X-Amz-Date": amz_date,
            "X-Amz-Expires": str(expires_in_sec),
            "X-Amz-SignedHeaders": "host",
        }
        canonical_query = urlencode(sorted(query_params.items()), quote_via=quote)
        canonical_request = "\n".join(
            [
                "GET",
                uri,
                canonical_query,
                f"host:{host}\n",
                "host",
                "UNSIGNED-PAYLOAD",
            ]
        )
        string_to_sign = "\n".join(
            [
                "AWS4-HMAC-SHA256",
                amz_date,
                scope,
                hashlib.sha256(canonical_request.encode("utf-8")).hexdigest(),
            ]
        )
        key_bytes = _signing_key(self.secret_key, date_stamp, self.region, "s3")
        signature = hmac.new(key_bytes, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()
        return f"{self.endpoint_url}{uri}?{canonical_query}&X-Amz-Signature={signature}"


StorageBackend = LocalFileStorageProvider | MinIOStorageProvider

_RUNTIME_STORAGE_MODE: str | None = None
_RUNTIME_STORAGE_ENDPOINT: str | None = None


def set_runtime_storage(mode: str | None = None, endpoint_url: str | None = None) -> None:
    """Configure active storage mode (`local` | `minio` | `auto`) at runtime."""
    global _RUNTIME_STORAGE_MODE, _RUNTIME_STORAGE_ENDPOINT
    _RUNTIME_STORAGE_MODE = mode.strip().lower() if mode and mode.strip() else None
    if endpoint_url is not None:
        _RUNTIME_STORAGE_ENDPOINT = endpoint_url.strip() or None


def get_active_storage_mode() -> str:
    """Return effective active storage backend identifier (`minio` or `local_storage`)."""
    settings = get_settings()
    mode = (_RUNTIME_STORAGE_MODE or settings.storage_mode or "auto").lower()
    if mode == "minio":
        return "minio"
    return "local_storage"


def get_storage_provider() -> StorageBackend:
    """Instantiate active object storage backend based on runtime/config mode."""
    settings = get_settings()
    if get_active_storage_mode() == "minio":
        endpoint = _RUNTIME_STORAGE_ENDPOINT or settings.storage_endpoint_url
        return MinIOStorageProvider(
            endpoint_url=endpoint,
            access_key=settings.storage_access_key,
            secret_key=settings.storage_secret_key,
            bucket=settings.storage_bucket,
            region=settings.storage_region,
        )
    return LocalFileStorageProvider()


async def check_minio_health(
    *,
    endpoint_url: str | None = None,
    access_key: str | None = None,
    secret_key: str | None = None,
    bucket: str | None = None,
    ensure_bucket: bool = False,
    timeout: float = 2.5,
) -> dict[str, Any]:
    """Check MinIO HTTP liveness and optionally ensure bucket readiness."""
    settings = get_settings()
    ep = (endpoint_url or _RUNTIME_STORAGE_ENDPOINT or settings.storage_endpoint_url).rstrip("/")
    bkt = bucket or settings.storage_bucket
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.get(f"{ep}/minio/health/live")
            if resp.status_code != 200:
                return {
                    "connected": False,
                    "endpoint_url": ep,
                    "bucket": bkt,
                    "error": f"MinIO returned HTTP {resp.status_code}",
                }
        if ensure_bucket:
            provider = MinIOStorageProvider(
                endpoint_url=ep,
                access_key=access_key or settings.storage_access_key,
                secret_key=secret_key or settings.storage_secret_key,
                bucket=bkt,
                region=settings.storage_region,
            )
            await provider.ensure_bucket()
        return {"connected": True, "endpoint_url": ep, "bucket": bkt}
    except Exception as exc:
        return {"connected": False, "endpoint_url": ep, "bucket": bkt, "error": str(exc)}
