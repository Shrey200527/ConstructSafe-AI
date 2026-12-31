"""Object storage abstraction supporting local disk and Neon Object Storage (S3 API).

Local storage remains the default (`STORAGE_BACKEND=local`) so existing offline
development and unit tests continue running with zero external dependencies.
When `STORAGE_BACKEND=neon`, `boto3` is imported lazily to talk to Neon Object
Storage using branch-scoped AWS-standard S3 credentials, SigV4, and path-style
addressing.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Protocol

from ..core.config import Settings, get_settings


class ObjectStorage(Protocol):
    """Minimal contract for storing and retrieving binary artifacts."""

    backend: str

    def put_file(self, local_path: Path, object_key: str, *, content_type: str | None = None) -> None: ...

    def download_file(self, object_key: str, local_path: Path) -> Path: ...

    def delete_object(self, object_key: str) -> None: ...

    def object_exists(self, object_key: str) -> bool: ...

    def presigned_get_url(self, object_key: str, *, expires_in: int = 3600) -> str | None: ...


def normalize_object_key(raw_key: str) -> str:
    """Validate and normalize a relative object key, preventing path traversal."""
    normalized = raw_key.replace("\\", "/").strip().lstrip("/")
    parts = [part for part in normalized.split("/") if part]
    if not parts or any(part in {".", ".."} for part in parts):
        raise ValueError(f"Invalid object storage key: {raw_key!r}")
    return "/".join(parts)


class LocalObjectStorage:
    """Filesystem-backed object storage rooted inside `base_dir`."""

    backend = "local"

    def __init__(self, base_dir: Path) -> None:
        self.base_dir = base_dir.resolve()

    def _resolve(self, object_key: str) -> Path:
        clean_key = normalize_object_key(object_key)
        candidate = (self.base_dir / clean_key).resolve()
        try:
            candidate.relative_to(self.base_dir)
        except ValueError as exc:
            raise ValueError("Object storage path escapes base directory.") from exc
        return candidate

    def put_file(self, local_path: Path, object_key: str, *, content_type: str | None = None) -> None:
        del content_type
        dst = self._resolve(object_key)
        dst.parent.mkdir(parents=True, exist_ok=True)
        src = local_path.resolve()
        if src == dst:
            return
        shutil.copy2(src, dst)

    def download_file(self, object_key: str, local_path: Path) -> Path:
        src = self._resolve(object_key)
        if not src.is_file():
            raise FileNotFoundError(f"Stored object not found: {object_key}")
        dst = local_path.resolve()
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src == dst:
            return dst
        shutil.copy2(src, dst)
        return dst

    def delete_object(self, object_key: str) -> None:
        try:
            target = self._resolve(object_key)
            target.unlink(missing_ok=True)
        except OSError:
            pass

    def object_exists(self, object_key: str) -> bool:
        try:
            return self._resolve(object_key).is_file()
        except ValueError:
            return False

    def presigned_get_url(self, object_key: str, *, expires_in: int = 3600) -> str | None:
        del object_key, expires_in
        return None


class NeonObjectStorage:
    """Neon S3-compatible object storage using lazy-imported boto3.

    Neon Object Storage requires SigV4 signing and path-style addressing.
    """

    backend = "neon"

    def __init__(
        self,
        *,
        bucket_name: str,
        endpoint_url: str,
        region_name: str,
        access_key_id: str,
        secret_access_key: str,
        client: object | None = None,
    ) -> None:
        self.bucket_name = bucket_name
        self.endpoint_url = endpoint_url.rstrip("/")
        self.region_name = region_name
        if client is not None:
            self._client = client
        else:
            import boto3  # type: ignore[import-not-found]
            from botocore.config import Config  # type: ignore[import-not-found]

            self._client = boto3.client(
                "s3",
                endpoint_url=self.endpoint_url,
                aws_access_key_id=access_key_id,
                aws_secret_access_key=secret_access_key,
                region_name=self.region_name,
                config=Config(
                    signature_version="s3v4",
                    s3={"addressing_style": "path"},
                ),
            )

    def put_file(self, local_path: Path, object_key: str, *, content_type: str | None = None) -> None:
        clean_key = normalize_object_key(object_key)
        extra_args = {"ContentType": content_type} if content_type else None
        if extra_args:
            self._client.upload_file(str(local_path), self.bucket_name, clean_key, ExtraArgs=extra_args)  # type: ignore[attr-defined]
        else:
            self._client.upload_file(str(local_path), self.bucket_name, clean_key)  # type: ignore[attr-defined]

    def download_file(self, object_key: str, local_path: Path) -> Path:
        clean_key = normalize_object_key(object_key)
        local_path.parent.mkdir(parents=True, exist_ok=True)
        self._client.download_file(self.bucket_name, clean_key, str(local_path))  # type: ignore[attr-defined]
        return local_path

    def delete_object(self, object_key: str) -> None:
        clean_key = normalize_object_key(object_key)
        self._client.delete_object(Bucket=self.bucket_name, Key=clean_key)  # type: ignore[attr-defined]

    def object_exists(self, object_key: str) -> bool:
        clean_key = normalize_object_key(object_key)
        try:
            self._client.head_object(Bucket=self.bucket_name, Key=clean_key)  # type: ignore[attr-defined]
            return True
        except Exception:
            return False

    def presigned_get_url(self, object_key: str, *, expires_in: int = 3600) -> str | None:
        clean_key = normalize_object_key(object_key)
        return self._client.generate_presigned_url(  # type: ignore[attr-defined]
            "get_object",
            Params={"Bucket": self.bucket_name, "Key": clean_key},
            ExpiresIn=expires_in,
        )


def get_object_storage(app_settings: Settings | None = None) -> ObjectStorage:
    """Return configured ObjectStorage (`local` default or `neon`)."""
    cfg = app_settings or get_settings()
    if cfg.storage_backend == "neon":
        missing = [
            name
            for name, val in (
                ("NEON_STORAGE_BUCKET", cfg.neon_storage_bucket),
                ("AWS_ENDPOINT_URL_S3", cfg.aws_endpoint_url_s3),
                ("AWS_REGION", cfg.aws_region),
                ("AWS_ACCESS_KEY_ID", cfg.aws_access_key_id),
                ("AWS_SECRET_ACCESS_KEY", cfg.aws_secret_access_key),
            )
            if not val or not val.strip()
        ]
        if missing:
            raise ValueError(
                "STORAGE_BACKEND=neon requires environment variables: " + ", ".join(missing)
            )
        return NeonObjectStorage(
            bucket_name=cfg.neon_storage_bucket.strip(),  # type: ignore[union-attr]
            endpoint_url=cfg.aws_endpoint_url_s3.strip(),  # type: ignore[union-attr]
            region_name=cfg.aws_region.strip(),
            access_key_id=cfg.aws_access_key_id.strip(),  # type: ignore[union-attr]
            secret_access_key=cfg.aws_secret_access_key.strip(),  # type: ignore[union-attr]
        )
    return LocalObjectStorage(cfg.resolve_path(cfg.data_dir))
