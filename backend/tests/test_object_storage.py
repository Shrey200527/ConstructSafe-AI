"""Unit tests for local/Neon object storage abstraction and SQLite migration helper."""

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
    NeonObjectStorage,
    get_object_storage,
    normalize_object_key,
)
from migrate_sqlite_to_postgres import (  # noqa: E402
    DETECTIONS_SEQ_SYNC_SQL,
    build_readonly_sqlite_url,
    describe_target_url_safely,
    migrate_database,
    resolve_target_url,
    sync_detections_sequence,
)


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
        return f"https://storage.neon.example/{Params['Bucket']}/{Params['Key']}?exp={ExpiresIn}"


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


def test_neon_object_storage_round_trip_with_fake_client(tmp_path: Path) -> None:
    src = tmp_path / "clip.mp4"
    src.write_bytes(b"neon-video-bytes")
    fake = _FakeS3Client()
    store = NeonObjectStorage(
        bucket_name="constructsafe-ai",
        endpoint_url="https://storage.neon.example/",
        region_name="ap-southeast-1",
        access_key_id="key",
        secret_access_key="secret",
        client=fake,
    )

    assert store.backend == "neon"
    assert store.endpoint_url == "https://storage.neon.example"
    assert store.region_name == "ap-southeast-1"

    store.put_file(src, "raw/uploads/clip.mp4", content_type="video/mp4")
    assert store.object_exists("raw/uploads/clip.mp4") is True
    assert fake.content_types[("constructsafe-ai", "raw/uploads/clip.mp4")] == "video/mp4"

    url = store.presigned_get_url("raw/uploads/clip.mp4", expires_in=900)
    assert url == "https://storage.neon.example/constructsafe-ai/raw/uploads/clip.mp4?exp=900"

    dst = tmp_path / "dl.mp4"
    store.download_file("raw/uploads/clip.mp4", dst)
    assert dst.read_bytes() == b"neon-video-bytes"

    store.delete_object("raw/uploads/clip.mp4")
    assert store.object_exists("raw/uploads/clip.mp4") is False


def test_neon_object_storage_configures_sigv4_path_style(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict = {}

    class _FakeBoto3:
        @staticmethod
        def client(service_name: str, **kwargs):
            captured["service_name"] = service_name
            captured.update(kwargs)
            return _FakeS3Client()

    monkeypatch.setitem(sys.modules, "boto3", _FakeBoto3)
    store = NeonObjectStorage(
        bucket_name="constructsafe-ai",
        endpoint_url="https://storage.neon.example/",
        region_name="ap-southeast-1",
        access_key_id="ak-test",
        secret_access_key="sk-test",
    )
    assert store.endpoint_url == "https://storage.neon.example"
    assert captured["service_name"] == "s3"
    assert captured["endpoint_url"] == "https://storage.neon.example"
    assert captured["region_name"] == "ap-southeast-1"
    assert captured["aws_access_key_id"] == "ak-test"
    assert captured["aws_secret_access_key"] == "sk-test"
    assert captured["config"].signature_version == "s3v4"
    assert captured["config"].s3 == {"addressing_style": "path"}


def test_get_object_storage_fails_closed_when_neon_missing_env() -> None:
    cfg = Settings(
        storage_backend="neon",
        neon_storage_bucket=None,
        aws_endpoint_url_s3=None,
        aws_access_key_id=None,
        aws_secret_access_key=None,
    )
    with pytest.raises(ValueError, match="NEON_STORAGE_BUCKET") as exc_info:
        get_object_storage(cfg)
    msg = str(exc_info.value)
    for var in ("NEON_STORAGE_BUCKET", "AWS_ENDPOINT_URL_S3", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"):
        assert var in msg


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


def test_sync_detections_sequence_executes_setval_on_postgresql() -> None:
    executed: list[str] = []

    class _FakeScalarResult:
        def scalar_one(self) -> int:
            return 12645

    class _FakeSession:
        def execute(self, stmt):
            executed.append(str(stmt))
            return _FakeScalarResult()

    assert sync_detections_sequence(_FakeSession(), "sqlite") is None  # type: ignore[arg-type]
    assert executed == []

    val = sync_detections_sequence(_FakeSession(), "postgresql")  # type: ignore[arg-type]
    assert val == 12645
    assert executed == [DETECTIONS_SEQ_SYNC_SQL]
    assert "pg_get_serial_sequence('public.detections', 'id')" in executed[0]
    assert "MAX(id)" in executed[0]


def test_migrate_database_rolls_back_all_tables_on_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import migrate_sqlite_to_postgres as mig

    src_db = tmp_path / "src_rb.db"
    dst_db = tmp_path / "dst_rb.db"
    src_url = f"sqlite:///{src_db.as_posix()}"
    dst_url = f"sqlite:///{dst_db.as_posix()}"

    src_engine = create_engine(src_url, future=True)
    Base.metadata.create_all(src_engine)
    vid_id = uuid4()
    with Session(src_engine) as db:
        db.add(
            Video(
                id=vid_id,
                source_filename="rollback.mp4",
                storage_path=f"{vid_id.hex}.mp4",
                content_type="video/mp4",
                file_size_bytes=555,
            )
        )
        db.add(ProcessingJob(video_id=vid_id, status="QUEUED", coverage_verified=False))
        db.commit()
    src_engine.dispose()

    def _boom(_dst_db, _dialect_name):
        raise RuntimeError("simulated sequence sync failure")

    monkeypatch.setattr(mig, "sync_detections_sequence", _boom)

    with pytest.raises(RuntimeError, match="simulated sequence sync failure"):
        migrate_database(source_url=src_url, target_url=dst_url, create_target_schema=True)

    dst_engine = create_engine(dst_url, future=True)
    with Session(dst_engine) as db:
        assert db.execute(select(Video)).scalars().all() == []
        assert db.execute(select(ProcessingJob)).scalars().all() == []
    dst_engine.dispose()


def test_resolve_target_url_and_redaction(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(ValueError, match="DATABASE_URL"):
        resolve_target_url(None)

    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://secret_user:secret_pass@ep-dev.neon.tech/neondb")
    assert resolve_target_url(None).startswith("postgresql+psycopg://")
    redacted = describe_target_url_safely(resolve_target_url(None))
    assert "secret_user" not in redacted
    assert "secret_pass" not in redacted
    assert redacted == "postgresql+psycopg://ep-dev.neon.tech/neondb"


def test_build_readonly_sqlite_url_enforces_read_only_on_windows(tmp_path: Path) -> None:
    from sqlalchemy import text
    from sqlalchemy.exc import OperationalError

    src_db = tmp_path / "ro_source.db"
    rw_engine = create_engine(f"sqlite:///{src_db.as_posix()}", future=True)
    Base.metadata.create_all(rw_engine)
    rw_engine.dispose()

    ro_url = build_readonly_sqlite_url(src_db)
    ro_engine = create_engine(ro_url, future=True, connect_args={"uri": True})
    try:
        with ro_engine.connect() as conn:
            assert conn.execute(text("SELECT count(*) FROM videos")).scalar_one() == 0
            with pytest.raises(OperationalError, match="readonly"):
                conn.execute(text("DELETE FROM videos"))
    finally:
        ro_engine.dispose()
