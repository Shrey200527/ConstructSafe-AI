"""Tests for /api/v1/analytics endpoints, coverage rules, and authorization."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest
from app.core.config import Settings, get_settings
from app.core.security import create_access_token, hash_password
from app.db.base import Base
from app.db.models import (
    Incident,
    ProcessingJob,
    RiskAssessment,
    SafetyScore,
    User,
    Video,
    Zone,
)
from app.db.session import get_db
from app.main import app
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

TEST_JWT_SECRET = "test-analytics-jwt-secret-key-at-least-32"
ADMIN_HEADERS: dict[str, str] = {}


@pytest.fixture()
def analytics_env(tmp_path: Path):
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _enable_fks(conn, _rec) -> None:
        cur = conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    settings = Settings(
        video_upload_dir=tmp_path / "uploads",
        database_url="sqlite:///:memory:",
        jwt_secret_key=TEST_JWT_SECRET,
    )

    with session_factory() as db:
        viewer = User(
            full_name="Analytics Viewer",
            email="viewer@analytics.test",
            password_hash=hash_password("StrongPass123!"),
            role="VIEWER",
            is_active=True,
        )
        db.add(viewer)
        db.commit()
        db.refresh(viewer)
        token, _ = create_access_token(
            user_id=viewer.id, role=viewer.role, app_settings=settings
        )
        ADMIN_HEADERS.clear()
        ADMIN_HEADERS["Authorization"] = f"Bearer {token}"

    def _override_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            yield client, session_factory
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def _seed_sample(session_factory) -> None:
    with session_factory() as db:
        v1 = Video(
            source_filename="a.mp4",
            storage_path="a.mp4",
            content_type="video/mp4",
            file_size_bytes=100,
            site_name="Pune Site",
        )
        v2 = Video(
            source_filename="b.mp4",
            storage_path="b.mp4",
            content_type="video/mp4",
            file_size_bytes=100,
            site_name="Mumbai Site",
        )
        z1 = Zone(
            zone_id="ZONE_A",
            name="Crane Zone",
            zone_type="RESTRICTED",
            criticality="HIGH",
            polygon=[[0.0, 0.0], [1.0, 0.0], [1.0, 1.0]],
        )
        j1 = ProcessingJob(video=v1, status="COMPLETED", coverage_verified=True)
        j2 = ProcessingJob(video=v2, status="COMPLETED", coverage_verified=False)
        db.add_all([v1, v2, z1, j1, j2])
        db.flush()

        db.add_all([
            Incident(
                source_incident_id="INC-1",
                video_id=v1.id,
                job_id=j1.id,
                zone_pk=z1.id,
                zone_id="ZONE_A",
                event_key="k1",
                event_type="NO_HELMET",
                start_timestamp_sec=1.0,
                confirmed_timestamp_sec=2.0,
                duration_sec=1.0,
                severity="HIGH",
                confidence=0.9,
                explanation="Helmet missing.",
                factors={},
                confirmation_status="CONFIRMED",
                status="OPEN",
                created_at=datetime(2026, 12, 10, 10, 0, tzinfo=timezone.utc),
            ),
            Incident(
                source_incident_id="INC-2",
                video_id=v2.id,
                job_id=j2.id,
                zone_id="ZONE_B",
                event_key="k2",
                event_type="RESTRICTED_ZONE_INTRUSION",
                start_timestamp_sec=3.0,
                confirmed_timestamp_sec=4.0,
                duration_sec=1.0,
                severity="CRITICAL",
                confidence=0.95,
                explanation="Zone entry.",
                factors={},
                confirmation_status="CONFIRMED",
                status="OPEN",
                created_at=datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc),
            ),
            SafetyScore(
                video_id=v1.id,
                job_id=j1.id,
                zone_pk=z1.id,
                assessment_scope="zone",
                scope_id="ZONE_A",
                score=84.0,
                status="CALCULATED",
                coverage_verified=True,
                incident_count=1,
                component_penalties={},
                score_version="v1",
                explanation="Verified.",
                created_at=datetime(2026, 12, 10, 11, 0, tzinfo=timezone.utc),
            ),
            SafetyScore(
                video_id=v2.id,
                job_id=j2.id,
                assessment_scope="video",
                scope_id=str(v2.id),
                score=None,
                status="INSUFFICIENT_COVERAGE",
                coverage_verified=False,
                incident_count=1,
                component_penalties={},
                score_version="v1",
                explanation="Withheld.",
                created_at=datetime(2026, 12, 12, 13, 0, tzinfo=timezone.utc),
            ),
            RiskAssessment(
                video_id=v1.id,
                job_id=j1.id,
                zone_pk=z1.id,
                zone_ref="ZONE_A",
                risk_level="HIGH",
                risk_score=7.5,
                incident_count=1,
                severity_weighted_count=3.0,
                contributors=["recurrence"],
                coverage_verified=True,
                created_at=datetime(2026, 12, 10, 11, 0, tzinfo=timezone.utc),
            ),
            RiskAssessment(
                video_id=v2.id,
                job_id=j2.id,
                zone_ref="ALL",
                risk_level="INSUFFICIENT_DATA",
                risk_score=None,
                incident_count=0,
                severity_weighted_count=None,
                contributors=[],
                coverage_verified=False,
                created_at=datetime(2026, 12, 12, 13, 0, tzinfo=timezone.utc),
            ),
        ])
        db.commit()


def test_analytics_requires_admin_auth(analytics_env) -> None:
    client, _sf = analytics_env
    for path in (
        "/api/v1/analytics/summary",
        "/api/v1/analytics/trends",
        "/api/v1/analytics/event-types",
        "/api/v1/analytics/zone-risk",
        "/api/v1/analytics/coverage",
    ):
        assert client.get(path).status_code == 401
        assert client.get(path, headers={"X-Admin-Token": "wrong"}).status_code == 401


def test_empty_dataset_reports_no_data_not_zero_score(analytics_env) -> None:
    client, _sf = analytics_env
    resp = client.get("/api/v1/analytics/summary", headers=ADMIN_HEADERS)
    assert resp.status_code == 200
    body = resp.json()
    assert body["confirmed_incident_count"] == 0
    assert body["latest_safety_score"] is None
    assert body["average_verified_safety_score"] is None
    assert body["coverage_status"] == "NO_DATA"
    assert body["ppe_compliance_available"] is False


def test_summary_excludes_insufficient_coverage_from_average(analytics_env) -> None:
    client, sf = analytics_env
    _seed_sample(sf)

    resp = client.get("/api/v1/analytics/summary", headers=ADMIN_HEADERS)
    assert resp.status_code == 200
    body = resp.json()
    assert body["confirmed_incident_count"] == 2
    assert body["severity_counts"] == {"HIGH": 1, "CRITICAL": 1}
    assert body["event_type_counts"] == {
        "NO_HELMET": 1,
        "RESTRICTED_ZONE_INTRUSION": 1,
    }
    assert body["average_verified_safety_score"] == 84.0
    assert body["latest_safety_score"] is None
    assert body["coverage_status"] == "INSUFFICIENT_COVERAGE"
    assert body["high_risk_zone_count"] == 1
    assert body["assessment_count"] == 4
    assert body["ppe_compliance_available"] is False


def test_site_and_date_filters_and_invalid_range(analytics_env) -> None:
    client, sf = analytics_env
    _seed_sample(sf)

    bad = client.get(
        "/api/v1/analytics/summary?date_from=2026-12-20&date_to=2026-12-10",
        headers=ADMIN_HEADERS,
    )
    assert bad.status_code == 422
    assert bad.json()["error"]["code"] == "VALIDATION_ERROR"

    pune = client.get(
        "/api/v1/analytics/summary?site_name=Pune+Site",
        headers=ADMIN_HEADERS,
    )
    assert pune.status_code == 200
    assert pune.json()["confirmed_incident_count"] == 1
    assert pune.json()["latest_safety_score"] == 84.0


@pytest.mark.parametrize("bucket", ["day", "week", "month"])
def test_trends_bucketing(analytics_env, bucket: str) -> None:
    client, sf = analytics_env
    _seed_sample(sf)

    resp = client.get(f"/api/v1/analytics/trends?bucket={bucket}", headers=ADMIN_HEADERS)
    assert resp.status_code == 200
    body = resp.json()
    assert body["bucket"] == bucket
    assert sum(p["count"] for p in body["incident_series"]) == 2
    assert sum(p["count"] for p in body["safety_score_series"]) == 1
    assert body["safety_score_series"][0]["value"] == 84.0


def test_event_types_zone_risk_and_coverage_endpoints(analytics_env) -> None:
    client, sf = analytics_env
    _seed_sample(sf)

    evt = client.get("/api/v1/analytics/event-types", headers=ADMIN_HEADERS)
    assert evt.status_code == 200
    assert evt.json()["total_confirmed_incidents"] == 2
    assert evt.json()["ppe_compliance_available"] is False

    zr = client.get("/api/v1/analytics/zone-risk", headers=ADMIN_HEADERS)
    assert zr.status_code == 200
    by_zone = {item["zone_id"]: item for item in zr.json()["items"]}
    assert by_zone["ZONE_A"]["risk_level"] == "HIGH"
    assert by_zone["ZONE_A"]["safety_score"] == 84.0
    assert by_zone["ALL"]["risk_level"] == "INSUFFICIENT_DATA"
    assert by_zone["ALL"]["risk_score"] is None

    cov = client.get("/api/v1/analytics/coverage", headers=ADMIN_HEADERS)
    assert cov.status_code == 200
    c = cov.json()
    assert c["total_jobs"] == 2
    assert c["verified_score_count"] == 1
    assert c["insufficient_coverage_score_count"] == 1
    assert c["verified_risk_count"] == 1
    assert c["insufficient_data_risk_count"] == 1
