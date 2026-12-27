"""Tests for read-only GET /api/v1/videos/{video_id} and GET /api/v1/jobs/{job_id}."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from app.core.config import Settings, get_settings
from app.core.security import create_access_token
from app.db.base import Base
from app.db.models import (
    Incident,
    ProcessingJob,
    RiskAssessment,
    SafetyScore,
    User,
    Video,
)
from app.db.session import get_db
from app.main import app
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

VALID_MP4_BYTES = b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isomiso2mp41" + b"\x00" * 64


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
        max_video_upload_size_bytes=2048,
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
            yield client, TestingSessionLocal
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_upload_links_resolve_via_get_video_and_get_job(test_env) -> None:
    client, _session_factory = test_env

    upload_resp = client.post(
        "/api/v1/videos",
        files={"file": ("site_demo.mp4", VALID_MP4_BYTES, "video/mp4")},
        data={"site_name": "North Ridge Tower"},
    )
    assert upload_resp.status_code == 202
    uploaded = upload_resp.json()
    assert uploaded["uploaded_at"].endswith("Z")

    video_resp = client.get(uploaded["links"]["video"])
    assert video_resp.status_code == 200
    video_body = video_resp.json()
    assert video_body["video_id"] == uploaded["video_id"]
    assert video_body["source_filename"] == "site_demo.mp4"
    assert video_body["content_type"] == "video/mp4"
    assert video_body["file_size_bytes"] == len(VALID_MP4_BYTES)
    assert video_body["bbox_format"] == "xyxy_pixels"
    assert video_body["site_name"] == "North Ridge Tower"
    assert video_body["uploaded_at"].endswith("Z")
    assert "storage_path" not in video_body
    assert video_body["latest_job"]["job_id"] == uploaded["job_id"]
    assert video_body["latest_job"]["status"] == "QUEUED"
    assert video_body["latest_job"]["stage"] is None
    assert video_body["latest_job"]["progress_pct"] is None
    assert video_body["latest_job"]["coverage_verified"] is False
    assert video_body["latest_job"]["updated_at"].endswith("Z")
    assert video_body["summary"] is None

    job_resp = client.get(uploaded["links"]["job"])
    assert job_resp.status_code == 200
    job_body = job_resp.json()
    assert job_body["job_id"] == uploaded["job_id"]
    assert job_body["video_id"] == uploaded["video_id"]
    assert job_body["status"] == "QUEUED"
    assert job_body["stage"] is None
    assert job_body["progress_pct"] is None
    assert job_body["frames_processed"] == 0
    assert job_body["coverage_verified"] is False
    assert job_body["error"] is None
    assert job_body["result_summary"] is None
    assert job_body["analysis_metadata"] is None
    assert job_body["started_at"] is None
    assert job_body["completed_at"] is None
    assert job_body["created_at"].endswith("Z")
    assert job_body["updated_at"].endswith("Z")


def test_video_with_no_jobs_returns_null_latest_job_and_summary(test_env) -> None:
    client, session_factory = test_env

    with session_factory() as db:
        video = Video(
            source_filename="no_jobs.mp4",
            storage_path="internal_secret_name.mp4",
            content_type="video/mp4",
            file_size_bytes=512,
        )
        db.add(video)
        db.commit()
        video_id = video.id

    resp = client.get(f"/api/v1/videos/{video_id}")
    assert resp.status_code == 200
    body = resp.json()
    assert body["video_id"] == str(video_id)
    assert body["latest_job"] is None
    assert body["summary"] is None
    assert "storage_path" not in body
    assert "internal_secret_name.mp4" not in resp.text


def test_video_with_multiple_jobs_returns_latest_and_breaks_ties_deterministically(
    test_env,
) -> None:
    client, session_factory = test_env
    base_time = datetime(2026, 12, 24, 8, 0, 0, tzinfo=timezone.utc)

    with session_factory() as db:
        video = Video(
            source_filename="multi.mp4",
            storage_path="multi_safe.mp4",
            content_type="video/mp4",
            file_size_bytes=1024,
        )
        older_job = ProcessingJob(
            video=video,
            status="COMPLETED",
            created_at=base_time,
            updated_at=base_time,
        )
        newer_low_id = UUID("00000000-0000-0000-0000-000000000001")
        newer_high_id = UUID("00000000-0000-0000-0000-000000000002")
        tie_time = base_time + timedelta(minutes=5)

        job_tie_low = ProcessingJob(
            id=newer_low_id,
            video=video,
            status="RUNNING",
            stage="DETECTING",
            progress_pct=25.0,
            created_at=tie_time,
            updated_at=tie_time,
        )
        job_tie_high = ProcessingJob(
            id=newer_high_id,
            video=video,
            status="RUNNING",
            stage="SAFETY_ANALYSIS",
            progress_pct=62.5,
            created_at=tie_time,
            updated_at=tie_time,
        )
        db.add_all([video, older_job, job_tie_low, job_tie_high])
        db.commit()
        video_id = video.id

    resp = client.get(f"/api/v1/videos/{video_id}")
    assert resp.status_code == 200
    latest = resp.json()["latest_job"]
    assert latest["job_id"] == str(newer_high_id)
    assert latest["stage"] == "SAFETY_ANALYSIS"
    assert latest["progress_pct"] == 62.5


def test_completed_job_returns_persisted_summary_without_inventing_scores(test_env) -> None:
    client, session_factory = test_env
    now = datetime(2026, 12, 24, 9, 0, 0, tzinfo=timezone.utc)

    with session_factory() as db:
        video = Video(
            source_filename="done.mp4",
            storage_path="done_safe.mp4",
            content_type="video/mp4",
            file_size_bytes=2048,
            duration_sec=42.5,
            frame_width=480,
            frame_height=854,
            fps=30.0,
            frame_count=1275,
        )
        job = ProcessingJob(
            video=video,
            status="COMPLETED",
            stage="FINALIZING",
            progress_pct=100.0,
            frames_processed=1275,
            coverage_verified=False,
            started_at=now,
            completed_at=now + timedelta(seconds=30),
        )
        incident = Incident(
            video=video,
            job=job,
            event_key="VID|NO_HELMET|1|start=1.000",
            event_type="NO_HELMET",
            start_timestamp_sec=1.0,
            confirmed_timestamp_sec=2.5,
            duration_sec=1.5,
            severity="MEDIUM",
            confidence=0.82,
            explanation="confirmed",
        )
        score = SafetyScore(
            video=video,
            job=job,
            assessment_scope="video",
            scope_id="VID",
            score=None,
            status="INSUFFICIENT_COVERAGE",
            coverage_verified=False,
            incident_count=0,
            component_penalties={
                "ppe_penalty": 0.0,
                "zone_penalty": 0.0,
                "proximity_penalty": 0.0,
                "behavior_penalty": 0.0,
                "recurrence_penalty": 0.0,
            },
            score_version="0.1-provisional",
            explanation="Coverage not verified.",
        )
        risk = RiskAssessment(
            video=video,
            job=job,
            zone_ref="ALL",
            risk_level="INSUFFICIENT_DATA",
            risk_score=None,
            incident_count=0,
            severity_weighted_count=None,
            contributors=["Assessment coverage has not been verified."],
            coverage_verified=False,
        )
        db.add_all([video, job, incident, score, risk])
        db.commit()
        video_id, job_id = video.id, job.id

    job_resp = client.get(f"/api/v1/jobs/{job_id}")
    assert job_resp.status_code == 200
    body = job_resp.json()
    assert body["result_summary"] == {
        "confirmed_incident_count": 1,
        "safety_score": {
            "score": None,
            "status": "INSUFFICIENT_COVERAGE",
            "score_version": "0.1-provisional",
        },
        "risk_status": "INSUFFICIENT_DATA",
    }

    video_resp = client.get(f"/api/v1/videos/{video_id}")
    assert video_resp.status_code == 200
    assert video_resp.json()["summary"] == body["result_summary"]


def test_multiple_zone_risk_rows_do_not_invent_rollup(test_env) -> None:
    client, session_factory = test_env

    with session_factory() as db:
        video = Video(
            source_filename="zones.mp4",
            storage_path="zones_safe.mp4",
            content_type="video/mp4",
            file_size_bytes=1024,
        )
        job = ProcessingJob(video=video, status="COMPLETED", coverage_verified=True)
        risk_a = RiskAssessment(
            video=video,
            job=job,
            zone_ref="ZONE_A",
            risk_level="LOW",
            risk_score=1.0,
            incident_count=1,
            severity_weighted_count=1.0,
            contributors=["low"],
            coverage_verified=True,
        )
        risk_b = RiskAssessment(
            video=video,
            job=job,
            zone_ref="ZONE_B",
            risk_level="HIGH",
            risk_score=6.0,
            incident_count=2,
            severity_weighted_count=6.0,
            contributors=["high"],
            coverage_verified=True,
        )
        db.add_all([video, job, risk_a, risk_b])
        db.commit()
        job_id = job.id

    resp = client.get(f"/api/v1/jobs/{job_id}")
    assert resp.status_code == 200
    assert resp.json()["result_summary"]["risk_status"] is None


def test_failed_job_exposes_safe_error_object(test_env) -> None:
    client, session_factory = test_env

    with session_factory() as db:
        video = Video(
            source_filename="corrupt.mp4",
            storage_path="corrupt_safe.mp4",
            content_type="video/mp4",
            file_size_bytes=512,
        )
        job = ProcessingJob(
            video=video,
            status="FAILED",
            stage="DETECTING",
            progress_pct=14.0,
            frames_processed=178,
            error_code="VIDEO_DECODE_FAILED",
            error_message="Unable to decode video stream at frame 178.",
        )
        db.add_all([video, job])
        db.commit()
        job_id = job.id

    resp = client.get(f"/api/v1/jobs/{job_id}")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "FAILED"
    assert body["error"] == {
        "code": "VIDEO_DECODE_FAILED",
        "message": "Unable to decode video stream at frame 178.",
    }
    assert body["result_summary"] is None


def test_unknown_video_and_job_uuids_return_404_envelope(test_env) -> None:
    client, _session_factory = test_env
    missing_id = uuid4()

    video_resp = client.get(f"/api/v1/videos/{missing_id}")
    assert video_resp.status_code == 404
    assert video_resp.json()["error"]["code"] == "VIDEO_NOT_FOUND"
    assert isinstance(video_resp.json()["error"]["details"], dict)

    job_resp = client.get(f"/api/v1/jobs/{missing_id}")
    assert job_resp.status_code == 404
    assert job_resp.json()["error"]["code"] == "JOB_NOT_FOUND"
    assert isinstance(job_resp.json()["error"]["details"], dict)


def test_invalid_uuids_return_422_standard_error_envelope(test_env) -> None:
    client, _session_factory = test_env

    for path in ("/api/v1/videos/not-a-uuid", "/api/v1/jobs/not-a-uuid"):
        resp = client.get(path)
        assert resp.status_code == 422
        body = resp.json()
        assert body["error"]["code"] == "VALIDATION_ERROR"
        assert isinstance(body["error"]["details"]["errors"], list)


def test_root_and_health_endpoints_still_ok(test_env) -> None:
    client, _session_factory = test_env

    assert client.get("/").status_code == 200
    assert client.get("/health").status_code == 200


def test_video_and_job_get_require_jwt_and_allow_viewer(test_env) -> None:
    client, _session_factory = test_env
    upload = client.post(
        "/api/v1/videos",
        files={"file": ("auth_check.mp4", VALID_MP4_BYTES, "video/mp4")},
    )
    assert upload.status_code == 202
    links = upload.json()["links"]

    # Viewer can read video and job details.
    assert client.get(links["video"], headers=client.viewer_headers).status_code == 200  # type: ignore[attr-defined]
    assert client.get(links["job"], headers=client.viewer_headers).status_code == 200  # type: ignore[attr-defined]

    # Unauthenticated requests are rejected.
    saved = client.headers.pop("Authorization")
    try:
        assert client.get(links["video"]).status_code == 401
        assert client.get(links["job"]).status_code == 401
    finally:
        client.headers["Authorization"] = saved

    # Worker-only endpoints must reject user JWTs (401).
    jwt_status = client.post(
        f"{links['job']}/status",
        json={"status": "RUNNING"},
    )
    assert jwt_status.status_code == 401


def test_job_retrieval_returns_persisted_analysis_metadata(test_env) -> None:
    """analysis_metadata written by the worker is returned by GET /jobs/{id}."""
    client, session_factory = test_env

    upload_resp = client.post(
        "/api/v1/videos",
        files={"file": ("meta.mp4", VALID_MP4_BYTES, "video/mp4")},
    )
    assert upload_resp.status_code == 202
    job_id = UUID(upload_resp.json()["job_id"])

    metadata = {
        "tracking_available": True,
        "behavior_analysis_status": "NOT_AVAILABLE",
        "ppe_observation_summary": {"hard_hat": "UNKNOWN"},
        "limitations": ["pose_observations_not_supplied"],
        "frame_count": 3,
        "frame_width": 1280,
        "frame_height": 720,
        "schema_version": "1.0",
        "bbox_format": "xyxy_pixels",
    }
    with session_factory() as db:
        job = db.get(ProcessingJob, job_id)
        assert job is not None
        job.analysis_metadata = metadata
        job.status = "COMPLETED"
        db.commit()

    resp = client.get(f"/api/v1/jobs/{job_id}")
    assert resp.status_code == 200
    assert resp.json()["analysis_metadata"] == metadata
