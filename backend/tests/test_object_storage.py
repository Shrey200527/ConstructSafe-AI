"""Unit tests for local/R2 object storage abstraction and SQLite migration helper."""

from __future__ import annotations

import sys
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "backend" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from app.core.config import Settings  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.models import ProcessingJob, Video, Zone  # noqa: E402
from app.services.object_storage import (  # noqa: E402
    LocalObjectStorage,
    R2ObjectStorage,
    get_object_storage,
    normalize_object_key,
)
from migrate_sqlite_to_postgres import migrate_database  # noqa: E402


class _FakeS3Client:
    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], bytes] = {}
        self.content_types: dict[tuple[str, str], str | None] = {}

    def upload_file(self, filename: str, bucket: str, key: str, ExtraArgs=None) -> None:
        self.objects[(bucket, key)] = Path(filename).read_bytes()
        self.content_types[(bucket, key)] = ExtraArgs.get("ContentType") if ExtraArgs else None

    def download_file(self, bucket: str, key: str, filename: str) -> None:
        if (bucket, key) not in self.objects:
            raise FileNotFoundError(key)
        Path(filename).write_bytes(self.objects[(bucket, key)])

    def delete_object(self, Bucket: str, Key: str) -> None:
        self.objects.pop((Bucket, Key), None)

    def head_object(self, Bucket: str, Key: str) -> dict:
        if (Bucket, Key) not in self.objects:
            raise RuntimeError("404")
        return {"ContentLength": len(self.objects[(Bucket, Key)])}

    def generate_presigned_url(self, operation: str, Params: dict, ExpiresIn: int) -> str:
        assert operation == "get_object"
        return f"https://r2.example/{Params['Bucket']}/{Params['Key']}?exp={ExpiresIn}"


def test_normalize_object_key_rejects_traversal() -> None:
    assert normalize_object_key("raw\\uploads\\abc.mp4") == "raw/uploads/abc.mp4"
    with pytest.raises(ValueError):
        normalize_object_key("../secret.env")
    with pytest.raises(ValueError):
        normalize_object_key("raw/../../etc/passwd")
    with pytest.raises(ValueError):
        normalize_object_key("")


def test_local_object_storage_round_trip(tmp_path: Path) -> None:
    src = tmp_path / "src.mp4"
    src.write_bytes(b"fake-video-bytes")
    store = LocalObjectStorage(tmp_path / "store")

    store.put_file(src, "raw/uploads/src.mp4", content_type="video/mp4")
    assert store.object_exists("raw/uploads/src.mp4") is True

    dst = tmp_path / "dl" / "out.mp4"
    store.download_file("raw/uploads/src.mp4", dst)
    assert dst.read_bytes() == b"fake-video-bytes"
    assert store.presigned_get_url("raw/uploads/src.mp4") is None

    store.delete_object("raw/uploads/src.mp4")
    assert store.object_exists("raw/uploads/src.mp4") is False


def test_r2_object_storage_round_trip_with_fake_client(tmp_path: Path) -> None:
    src = tmp_path / "clip.mp4"
    src.write_bytes(b"r2-video-bytes")
    fake = _FakeS3Client()
    store = R2ObjectStorage(
        account_id="acct123",
        bucket_name="constructsafe-ai",
        access_key_id="key",
        secret_access_key="secret",
        client=fake,
    )

    store.put_file(src, "raw/uploads/clip.mp4", content_type="video/mp4")
    assert store.object_exists("raw/uploads/clip.mp4") is True
    assert fake.content_types[("constructsafe-ai", "raw/uploads/clip.mp4")] == "video/mp4"

    url = store.presigned_get_url("raw/uploads/clip.mp4", expires_in=900)
    assert url == "https://r2.example/constructsafe-ai/raw/uploads/clip.mp4?exp=900"

    dst = tmp_path / "dl.mp4"
    store.download_file("raw/uploads/clip.mp4", dst)
    assert dst.read_bytes() == b"r2-video-bytes"

    store.delete_object("raw/uploads/clip.mp4")
    assert store.object_exists("raw/uploads/clip.mp4") is False


def test_get_object_storage_fails_closed_when_r2_missing_env() -> None:
    cfg = Settings(storage_backend="r2")
    with pytest.raises(ValueError, match="R2_ACCOUNT_ID"):
        get_object_storage(cfg)


def test_migrate_sqlite_to_disposable_target_is_idempotent(tmp_path: Path) -> None:
    src_db = tmp_path / "source.db"
    dst_db = tmp_path / "target.db"
    src_url = f"sqlite:///{src_db.as_posix()}"
    dst_url = f"sqlite:///{dst_db.as_posix()}"

    src_engine = create_engine(src_url, future=True)
    Base.metadata.create_all(src_engine)
    vid_id = uuid4()
    with Session(src_engine) as db:
        db.add(
            Video(
                id=vid_id,
                source_filename="sample.mp4",
                storage_path=f"{vid_id.hex}.mp4",
                content_type="video/mp4",
                file_size_bytes=1234,
            )
        )
        db.add(ProcessingJob(video_id=vid_id, status="QUEUED", coverage_verified=False))
        db.add(
            Zone(
                zone_id="ZONE_TEST",
                name="Test Zone",
                zone_type="RESTRICTED",
                criticality="HIGH",
                polygon=[[0.1, 0.1], [0.5, 0.1], [0.5, 0.5]],
                is_active=True,
            )
        )
        db.commit()
    src_engine.dispose()

    first = migrate_database(source_url=src_url, target_url=dst_url, create_target_schema=True)
    assert first["videos"]["source"] == 1 and first["videos"]["target"] == 1
    assert first["processing_jobs"]["source"] == 1 and first["processing_jobs"]["target"] == 1
    assert first["zones"]["source"] == 1 and first["zones"]["target"] == 1
    assert all(entry["matches"] == 1 for entry in first.values())

    # Re-running is idempotent (ON CONFLICT DO NOTHING) — no duplicates.
    second = migrate_database(source_url=src_url, target_url=dst_url, create_target_schema=False)
    assert all(entry["matches"] == 1 for entry in second.values())

    dst_engine = create_engine(dst_url, future=True)
    with Session(dst_engine) as db:
        assert len(db.execute(select(Video)).scalars().all()) == 1
        assert len(db.execute(select(ProcessingJob)).scalars().all()) == 1
        assert len(db.execute(select(Zone)).scalars().all()) == 1
    dst_engine.dispose()
