"""Tests for read-only GET /api/v1/incidents and GET /api/v1/incidents/{incident_id}."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from app.core.config import Settings, get_settings
from app.core.security import create_access_token
from app.db.base import Base
from app.db.models import Incident, ProcessingJob, User, Video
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


def _seed_incidents(session_factory):
    """Seed two videos, two jobs, three confirmed incidents, and one unconfirmed record."""
    base_time = datetime(2026, 12, 24, 10, 0, 0, tzinfo=timezone.utc)  # noqa: UP017
    inc_tie_low = UUID("00000000-0000-0000-0000-000000000010")
    inc_tie_high = UUID("00000000-0000-0000-0000-000000000020")
    inc_older = UUID("00000000-0000-0000-0000-000000000005")
    inc_unconfirmed = UUID("00000000-0000-0000-0000-000000000099")

    with session_factory() as db:
        video_a = Video(
            source_filename="site_a.mp4",
            storage_path="internal_a.mp4",
            content_type="video/mp4",
            file_size_bytes=1024,
        )
        video_b = Video(
            source_filename="site_b.mp4",
            storage_path="internal_b.mp4",
            content_type="video/mp4",
            file_size_bytes=2048,
        )
        job_a = ProcessingJob(video=video_a, status="COMPLETED")
        job_b = ProcessingJob(video=video_b, status="COMPLETED")

        older = Incident(
            id=inc_older,
            source_incident_id="INC-OLDER000001",
            video=video_a,
            job=job_a,
            zone_id=None,
            event_key="VID_A:NO_HELMET:1|start=1.000",
            event_type="NO_HELMET",
            track_id="1",
            start_timestamp_sec=1.0,
            confirmed_timestamp_sec=2.2,
            duration_sec=1.2,
            severity="MEDIUM",
            confidence=0.81,
            evidence_frame_index=30,
            evidence_storage_path="evidence/secret_frame_30.jpg",
            explanation="NO_HELMET confirmed after 4 observations over 1.20s.",
            factors={"observation_count": 4, "ppe_type": "helmet"},
            confirmation_status="CONFIRMED",
            status="OPEN",
            created_at=base_time,
            updated_at=base_time,
        )
        tie_low = Incident(
            id=inc_tie_low,
            source_incident_id="INC-TIELOW00002",
            video=video_a,
            job=job_a,
            zone_id="ZONE_CRANE_01",
            event_key="VID_A|RESTRICTED_ZONE_INTRUSION|17|ZONE_CRANE_01|start=4.000",
            event_type="RESTRICTED_ZONE_INTRUSION",
            track_id="17",
            start_timestamp_sec=4.0,
            confirmed_timestamp_sec=5.5,
            duration_sec=1.5,
            severity="HIGH",
            confidence=0.92,
            evidence_frame_index=120,
            explanation="RESTRICTED_ZONE_INTRUSION confirmed.",
            factors={"zone_name": "Crane Perimeter"},
            confirmation_status="CONFIRMED",
            status="UNDER_REVIEW",
            created_at=base_time + timedelta(minutes=5),
            updated_at=base_time + timedelta(minutes=6),
        )
        tie_high = Incident(
            id=inc_tie_high,
            source_incident_id="INC-TIEHIGH0003",
            video=video_b,
            job=job_b,
            zone_id="MACHINE_CRANE_01",
            event_key="VID_B|UNSAFE_PROXIMITY|22|MACHINE_CRANE_01|start=2.000",
            event_type="UNSAFE_PROXIMITY",
            track_id="22",
            start_timestamp_sec=2.0,
            confirmed_timestamp_sec=3.0,
            duration_sec=1.0,
            severity="CRITICAL",
            confidence=0.95,
            evidence_frame_index=60,
            explanation="UNSAFE_PROXIMITY confirmed.",
            factors={"equipment_id": "CRANE_01"},
            confirmation_status="CONFIRMED",
            status="ESCALATED",
            created_at=base_time + timedelta(minutes=5),
            updated_at=base_time + timedelta(minutes=7),
        )
        unconfirmed = Incident(
            id=inc_unconfirmed,
            source_incident_id="INC-INVALID0004",
            video=video_b,
            job=job_b,
            zone_id=None,
            event_key="VID_B:NO_VEST:99|start=9.000",
            event_type="NO_VEST",
            track_id="99",
            start_timestamp_sec=9.0,
            confirmed_timestamp_sec=10.0,
            duration_sec=1.0,
            severity="MEDIUM",
            confidence=0.6,
            evidence_frame_index=270,
            explanation="Dismissed false positive.",
            factors={},
            confirmation_status="DISMISSED_FALSE_POSITIVE",
            status="OPEN",
            created_at=base_time + timedelta(minutes=10),
            updated_at=base_time + timedelta(minutes=10),
        )
        db.add_all([video_a, video_b, job_a, job_b, older, tie_low, tie_high, unconfirmed])
        db.commit()

        return {
            "video_a": video_a.id,
            "video_b": video_b.id,
            "job_a": job_a.id,
            "job_b": job_b.id,
            "older": inc_older,
            "tie_low": inc_tie_low,
            "tie_high": inc_tie_high,
            "unconfirmed": inc_unconfirmed,
        }


def test_empty_incident_list(test_env) -> None:
    client, _session_factory = test_env

    resp = client.get("/api/v1/incidents")
    assert resp.status_code == 200
    assert resp.json() == {
        "items": [],
        "total": 0,
        "limit": 20,
        "offset": 0,
    }


def test_list_incidents_deterministic_ordering_and_excludes_unconfirmed(test_env) -> None:
    client, session_factory = test_env
    seeded = _seed_incidents(session_factory)

    resp = client.get("/api/v1/incidents")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 3
    assert body["limit"] == 20
    assert body["offset"] == 0

    returned_ids = [item["incident_id"] for item in body["items"]]
    assert returned_ids == [
        str(seeded["tie_high"]),
        str(seeded["tie_low"]),
        str(seeded["older"]),
    ]
    assert str(seeded["unconfirmed"]) not in returned_ids
    assert "evidence_storage_path" not in resp.text
    assert "secret_frame_30.jpg" not in resp.text
    assert "zone_pk" not in resp.text


def test_pagination_limits_and_offsets(test_env) -> None:
    client, session_factory = test_env
    seeded = _seed_incidents(session_factory)

    page_1 = client.get("/api/v1/incidents?limit=2&offset=0").json()
    assert page_1["total"] == 3
    assert page_1["limit"] == 2
    assert page_1["offset"] == 0
    assert [i["incident_id"] for i in page_1["items"]] == [
        str(seeded["tie_high"]),
        str(seeded["tie_low"]),
    ]

    page_2 = client.get("/api/v1/incidents?limit=2&offset=2").json()
    assert page_2["total"] == 3
    assert [i["incident_id"] for i in page_2["items"]] == [str(seeded["older"])]


def test_filtering_by_video_job_severity_event_type_and_status(test_env) -> None:
    client, session_factory = test_env
    seeded = _seed_incidents(session_factory)

    by_video = client.get(f"/api/v1/incidents?video_id={seeded['video_a']}").json()
    assert by_video["total"] == 2
    assert [i["incident_id"] for i in by_video["items"]] == [
        str(seeded["tie_low"]),
        str(seeded["older"]),
    ]

    by_job = client.get(f"/api/v1/incidents?job_id={seeded['job_b']}").json()
    assert by_job["total"] == 1
    assert by_job["items"][0]["incident_id"] == str(seeded["tie_high"])

    by_severity = client.get("/api/v1/incidents?severity=CRITICAL").json()
    assert by_severity["total"] == 1
    assert by_severity["items"][0]["incident_id"] == str(seeded["tie_high"])

    by_event_type = client.get("/api/v1/incidents?event_type=NO_HELMET").json()
    assert by_event_type["total"] == 1
    assert by_event_type["items"][0]["incident_id"] == str(seeded["older"])

    by_status = client.get("/api/v1/incidents?status=UNDER_REVIEW").json()
    assert by_status["total"] == 1
    assert by_status["items"][0]["incident_id"] == str(seeded["tie_low"])

    combined = client.get(
        f"/api/v1/incidents?video_id={seeded['video_a']}&severity=MEDIUM&status=OPEN"
    ).json()
    assert combined["total"] == 1
    assert combined["items"][0]["incident_id"] == str(seeded["older"])


def test_get_single_incident_preserves_opaque_fields_and_utc_timestamps(test_env) -> None:
    client, session_factory = test_env
    seeded = _seed_incidents(session_factory)

    resp = client.get(f"/api/v1/incidents/{seeded['older']}")
    assert resp.status_code == 200
    body = resp.json()
    assert body["incident_id"] == str(seeded["older"])
    assert body["source_incident_id"] == "INC-OLDER000001"
    assert body["incident_id"] != body["source_incident_id"]
    assert body["video_id"] == str(seeded["video_a"])
    assert body["job_id"] == str(seeded["job_a"])
    assert body["zone_id"] is None
    assert body["event_key"] == "VID_A:NO_HELMET:1|start=1.000"
    assert body["event_type"] == "NO_HELMET"
    assert body["track_id"] == "1"
    assert body["start_timestamp_sec"] == 1.0
    assert body["confirmed_timestamp_sec"] == 2.2
    assert body["duration_sec"] == 1.2
    assert body["severity"] == "MEDIUM"
    assert body["confidence"] == 0.81
    assert body["evidence_frame_index"] == 30
    assert body["explanation"] == "NO_HELMET confirmed after 4 observations over 1.20s."
    assert body["factors"] == {"observation_count": 4, "ppe_type": "helmet"}
    assert body["confirmation_status"] == "CONFIRMED"
    assert body["status"] == "OPEN"
    assert body["created_at"].endswith("Z")
    assert body["updated_at"].endswith("Z")
    assert "evidence_storage_path" not in body
    assert "secret_frame_30.jpg" not in resp.text


def test_unconfirmed_incident_not_accessible_by_id(test_env) -> None:
    client, session_factory = test_env
    seeded = _seed_incidents(session_factory)

    resp = client.get(f"/api/v1/incidents/{seeded['unconfirmed']}")
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "INCIDENT_NOT_FOUND"


def test_unknown_incident_uuid_returns_404_envelope(test_env) -> None:
    client, _session_factory = test_env
    missing = uuid4()

    resp = client.get(f"/api/v1/incidents/{missing}")
    assert resp.status_code == 404
    body = resp.json()
    assert body["error"]["code"] == "INCIDENT_NOT_FOUND"
    assert isinstance(body["error"]["details"], dict)


def test_invalid_uuid_and_query_params_return_422_envelope(test_env) -> None:
    client, _session_factory = test_env

    for bad_path in (
        "/api/v1/incidents/not-a-uuid",
        "/api/v1/incidents?video_id=not-a-uuid",
        "/api/v1/incidents?job_id=not-a-uuid",
        "/api/v1/incidents?severity=EXTREME",
        "/api/v1/incidents?limit=0",
        "/api/v1/incidents?limit=101",
        "/api/v1/incidents?offset=-1",
        "/api/v1/incidents?event_type=",
        "/api/v1/incidents?status=",
    ):
        resp = client.get(bad_path)
        assert resp.status_code == 422, f"Expected 422 for {bad_path}, got {resp.status_code}"
        body = resp.json()
        assert body["error"]["code"] == "VALIDATION_ERROR"
        assert isinstance(body["error"]["details"]["errors"], list)


def test_video_upload_and_retrieval_remain_functional(test_env) -> None:
    client, _session_factory = test_env

    upload = client.post(
        "/api/v1/videos",
        files={"file": ("regression.mp4", VALID_MP4_BYTES, "video/mp4")},
    )
    assert upload.status_code == 202
    links = upload.json()["links"]
    assert client.get(links["video"]).status_code == 200
    assert client.get(links["job"]).status_code == 200
    assert client.get("/").status_code == 200
    assert client.get("/health").status_code == 200


def test_incidents_require_jwt_and_allow_viewer(test_env) -> None:
    client, session_factory = test_env
    seeded = _seed_incidents(session_factory)

    # Viewer can read incident list and details.
    assert client.get("/api/v1/incidents", headers=client.viewer_headers).status_code == 200  # type: ignore[attr-defined]
    assert client.get(
        f"/api/v1/incidents/{seeded['older']}",
        headers=client.viewer_headers,  # type: ignore[attr-defined]
    ).status_code == 200

    # Unauthenticated requests are rejected.
    saved = client.headers.pop("Authorization")
    try:
        assert client.get("/api/v1/incidents").status_code == 401
        assert client.get(f"/api/v1/incidents/{seeded['older']}").status_code == 401
    finally:
        client.headers["Authorization"] = saved
