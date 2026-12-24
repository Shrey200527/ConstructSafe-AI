"""Tests for POST /api/v1/videos upload validation, storage, DB writes, and error envelopes."""

from __future__ import annotations

from pathlib import Path
from uuid import UUID

import pytest
from app.core.config import Settings, get_settings
from app.core.security import create_access_token
from app.db.base import Base
from app.db.models import ProcessingJob, User, Video
from app.db.session import get_db
from app.main import app
from app.services.video_storage import (
    generate_storage_filename,
    has_valid_video_signature,
    sanitize_display_filename,
)
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

VALID_MP4_BYTES = b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isomiso2mp41" + b"\x00" * 64
VALID_MKV_BYTES = b"\x1a\x45\xdf\xa3\x93\x42\x82\x88matroska" + b"\x00" * 64
VALID_AVI_BYTES = b"RIFF\x24\x00\x00\x00AVI LIST" + b"\x00" * 64


@pytest.fixture()
def test_env(tmp_path: Path):
    """Provide isolated SQLite DB, temp upload dir, and FastAPI TestClient."""
    upload_dir = tmp_path / "uploads"
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _enable_sqlite_fks(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    test_settings = Settings(
        video_upload_dir=upload_dir,
        max_video_upload_size_bytes=1024,
        database_url="sqlite:///:memory:",
        jwt_secret_key="test-jwt-secret-key-at-least-32-bytes-long!",
        worker_api_token="test-worker-token-secret",
    )

    with TestingSessionLocal() as db:
        officer = User(
            full_name="Safety Officer",
            email="officer@constructsafe.test",
            password_hash="$argon2id$placeholder",
            role="SAFETY_OFFICER",
            is_active=True,
        )
        viewer = User(
            full_name="Read Only Viewer",
            email="viewer@constructsafe.test",
            password_hash="$argon2id$placeholder",
            role="VIEWER",
            is_active=True,
        )
        db.add_all([officer, viewer])
        db.commit()
        db.refresh(officer)
        db.refresh(viewer)
        officer_token, _ = create_access_token(
            user_id=officer.id, role=officer.role, app_settings=test_settings
        )
        viewer_token, _ = create_access_token(
            user_id=viewer.id, role=viewer.role, app_settings=test_settings
        )

    def _override_get_db():
        session = TestingSessionLocal()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_settings] = lambda: test_settings

    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            client.headers.update({"Authorization": f"Bearer {officer_token}"})
            client.viewer_headers = {"Authorization": f"Bearer {viewer_token}"}  # type: ignore[attr-defined]
            yield client, TestingSessionLocal, upload_dir, test_settings
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_root_and_health_routes_unchanged(test_env) -> None:
    client, _session_factory, _upload_dir, _settings = test_env

    root_resp = client.get("/")
    assert root_resp.status_code == 200
    assert root_resp.json() == {
        "project": "ConstructSafe AI",
        "description": "Construction Site Safety Intelligence API",
        "version": "0.1.0",
        "status": "running",
        "documentation": "/docs",
    }

    health_resp = client.get("/health")
    assert health_resp.status_code == 200
    assert health_resp.json() == {
        "status": "healthy",
        "project": "ConstructSafe AI",
    }


def test_valid_video_upload_creates_video_and_queued_job(test_env) -> None:
    client, session_factory, upload_dir, _settings = test_env

    resp = client.post(
        "/api/v1/videos",
        files={"file": ("site_clip.mp4", VALID_MP4_BYTES, "video/mp4")},
        data={"site_name": "  North Ridge Tower  "},
    )

    assert resp.status_code == 202
    body = resp.json()
    video_id = UUID(body["video_id"])
    job_id = UUID(body["job_id"])

    assert body["status"] == "QUEUED"
    assert body["source_filename"] == "site_clip.mp4"
    assert body["content_type"] == "video/mp4"
    assert body["file_size_bytes"] == len(VALID_MP4_BYTES)
    assert body["uploaded_at"]
    assert body["links"] == {
        "video": f"/api/v1/videos/{video_id}",
        "job": f"/api/v1/jobs/{job_id}",
    }

    with session_factory() as db:
        video = db.get(Video, video_id)
        job = db.get(ProcessingJob, job_id)
        assert video is not None
        assert job is not None
        assert video.source_filename == "site_clip.mp4"
        assert video.storage_path == f"{video_id.hex}.mp4"
        assert video.site_name == "North Ridge Tower"
        assert video.file_size_bytes == len(VALID_MP4_BYTES)
        assert job.video_id == video_id
        assert job.status == "QUEUED"
        assert job.coverage_verified is False

        stored_file = upload_dir / video.storage_path
        assert stored_file.exists()
        assert stored_file.read_bytes() == VALID_MP4_BYTES


def test_accepts_octet_stream_and_empty_mime_for_valid_mkv(test_env) -> None:
    client, session_factory, _upload_dir, _settings = test_env

    resp = client.post(
        "/api/v1/videos",
        files={"file": ("camera_feed.mkv", VALID_MKV_BYTES, "application/octet-stream")},
    )
    assert resp.status_code == 202
    body = resp.json()
    assert body["content_type"] == "video/x-matroska"

    with session_factory() as db:
        assert db.query(Video).count() == 1
        assert db.query(ProcessingJob).count() == 1


def test_empty_file_rejected_and_not_stored(test_env) -> None:
    client, session_factory, upload_dir, _settings = test_env

    resp = client.post(
        "/api/v1/videos",
        files={"file": ("empty.mp4", b"", "video/mp4")},
    )
    assert resp.status_code == 400
    body = resp.json()
    assert body["error"]["code"] == "INVALID_FILE"
    assert "empty" in body["error"]["message"].lower()
    assert isinstance(body["error"]["details"], dict)

    assert not list(upload_dir.glob("*"))
    with session_factory() as db:
        assert db.query(Video).count() == 0
        assert db.query(ProcessingJob).count() == 0


def test_unsupported_extension_rejected(test_env) -> None:
    client, session_factory, upload_dir, _settings = test_env

    resp = client.post(
        "/api/v1/videos",
        files={"file": ("script.exe", b"MZ\x90\x00", "application/octet-stream")},
    )
    assert resp.status_code == 415
    body = resp.json()
    assert body["error"]["code"] == "UNSUPPORTED_MEDIA_TYPE"
    assert ".mp4" in body["error"]["details"]["accepted_extensions"]

    assert not upload_dir.exists() or not list(upload_dir.glob("*"))
    with session_factory() as db:
        assert db.query(Video).count() == 0


def test_spoofed_extension_with_non_video_content_rejected(test_env) -> None:
    client, session_factory, upload_dir, _settings = test_env

    resp = client.post(
        "/api/v1/videos",
        files={"file": ("fake_video.mp4", b"%PDF-1.7 not actually a video", "video/mp4")},
    )
    assert resp.status_code == 400
    body = resp.json()
    assert body["error"]["code"] == "INVALID_FILE"
    assert not list(upload_dir.glob("*"))

    with session_factory() as db:
        assert db.query(Video).count() == 0


def test_oversized_upload_rejected_and_partial_file_cleaned(test_env) -> None:
    client, session_factory, upload_dir, settings = test_env
    oversized = VALID_MP4_BYTES + b"\x00" * (settings.max_video_upload_size_bytes + 50)

    resp = client.post(
        "/api/v1/videos",
        files={"file": ("huge.mp4", oversized, "video/mp4")},
    )
    assert resp.status_code == 413
    body = resp.json()
    assert body["error"]["code"] == "FILE_TOO_LARGE"
    assert body["error"]["details"]["max_file_size_bytes"] == settings.max_video_upload_size_bytes

    assert not list(upload_dir.glob("*"))
    with session_factory() as db:
        assert db.query(Video).count() == 0
        assert db.query(ProcessingJob).count() == 0


def test_mismatched_non_video_mime_rejected(test_env) -> None:
    client, _session_factory, _upload_dir, _settings = test_env

    resp = client.post(
        "/api/v1/videos",
        files={"file": ("clip.mp4", VALID_MP4_BYTES, "application/pdf")},
    )
    assert resp.status_code == 415
    assert resp.json()["error"]["code"] == "UNSUPPORTED_MEDIA_TYPE"


def test_database_failure_rolls_back_and_deletes_uploaded_file(tmp_path: Path) -> None:
    upload_dir = tmp_path / "uploads"
    test_settings = Settings(
        video_upload_dir=upload_dir,
        max_video_upload_size_bytes=1024,
        database_url="sqlite:///:memory:",
        jwt_secret_key="test-jwt-secret-key-at-least-32-bytes-long!",
    )
    active_user = User(
        id=UUID("00000000-0000-0000-0000-000000000111"),
        full_name="Safety Officer",
        email="officer@constructsafe.test",
        password_hash="$argon2id$placeholder",
        role="SAFETY_OFFICER",
        is_active=True,
    )
    token, _ = create_access_token(
        user_id=active_user.id, role=active_user.role, app_settings=test_settings
    )

    class FailingSession:
        def __init__(self) -> None:
            self.rolled_back = False

        def get(self, model, key):
            if model is User and key == active_user.id:
                return active_user
            return None

        def add(self, _obj) -> None:
            pass

        def commit(self) -> None:
            raise SQLAlchemyError("simulated DB failure")

        def refresh(self, _obj) -> None:
            pass

        def rollback(self) -> None:
            self.rolled_back = True

    failing_session = FailingSession()

    app.dependency_overrides[get_db] = lambda: failing_session
    app.dependency_overrides[get_settings] = lambda: test_settings
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            resp = client.post(
                "/api/v1/videos",
                files={"file": ("valid.mp4", VALID_MP4_BYTES, "video/mp4")},
                headers={"Authorization": f"Bearer {token}"},
            )
    finally:
        app.dependency_overrides.clear()

    assert resp.status_code == 500
    body = resp.json()
    assert body["error"]["code"] == "INTERNAL_ERROR"
    assert "simulated DB failure" not in body["error"]["message"]
    assert failing_session.rolled_back is True
    assert not list(upload_dir.glob("*"))


def test_missing_file_uses_standard_error_envelope(test_env) -> None:
    client, _session_factory, _upload_dir, _settings = test_env

    resp = client.post("/api/v1/videos")
    assert resp.status_code == 422
    body = resp.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert isinstance(body["error"]["details"]["errors"], list)


def test_safe_filename_generation_and_path_traversal_sanitization() -> None:
    sample_id = UUID("550e8400-e29b-41d4-a716-446655440000")
    safe_name = generate_storage_filename(sample_id, ".mp4")
    assert safe_name == "550e8400e29b41d4a716446655440000.mp4"
    assert "/" not in safe_name and "\\" not in safe_name

    assert sanitize_display_filename(r"..\..\evil\clip.mp4") == "clip.mp4"
    assert sanitize_display_filename("../../secret/site_video.mov") == "site_video.mov"

    assert has_valid_video_signature(VALID_MP4_BYTES, ".mp4") is True
    assert has_valid_video_signature(VALID_AVI_BYTES, ".avi") is True
    assert has_valid_video_signature(VALID_MKV_BYTES, ".mkv") is True
    assert has_valid_video_signature(b"not-a-video", ".mp4") is False


def test_path_traversal_filename_stored_safely(test_env) -> None:
    client, session_factory, upload_dir, _settings = test_env

    resp = client.post(
        "/api/v1/videos",
        files={"file": (r"..\..\outside\clip.mp4", VALID_MP4_BYTES, "video/mp4")},
    )
    assert resp.status_code == 202
    body = resp.json()
    assert body["source_filename"] == "clip.mp4"

    files = list(upload_dir.iterdir())
    assert len(files) == 1
    assert files[0].parent == upload_dir.resolve()
    with session_factory() as db:
        video = db.get(Video, UUID(body["video_id"]))
        assert video is not None
        assert video.storage_path == files[0].name


def test_site_name_over_150_chars_rejected(test_env) -> None:
    client, _session_factory, upload_dir, _settings = test_env

    resp = client.post(
        "/api/v1/videos",
        files={"file": ("clip.mp4", VALID_MP4_BYTES, "video/mp4")},
        data={"site_name": "X" * 151},
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"
    assert not upload_dir.exists() or not list(upload_dir.glob("*"))


def test_unknown_route_uses_standard_error_envelope(test_env) -> None:
    client, _session_factory, _upload_dir, _settings = test_env

    resp = client.get("/api/v1/does-not-exist")
    assert resp.status_code == 404
    body = resp.json()
    assert body["error"]["code"] == "NOT_FOUND"
    assert isinstance(body["error"]["message"], str)


def test_video_upload_requires_auth_and_blocks_viewer(test_env) -> None:
    client, _session_factory, _upload_dir, _settings = test_env

    saved = client.headers.pop("Authorization")
    try:
        unauth = client.post(
            "/api/v1/videos",
            files={"file": ("clip.mp4", VALID_MP4_BYTES, "video/mp4")},
        )
        assert unauth.status_code == 401
    finally:
        client.headers["Authorization"] = saved

    forbidden = client.post(
        "/api/v1/videos",
        files={"file": ("clip.mp4", VALID_MP4_BYTES, "video/mp4")},
        headers=client.viewer_headers,  # type: ignore[attr-defined]
    )
    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == "FORBIDDEN"
