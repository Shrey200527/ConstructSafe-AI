"""Comprehensive tests for real database-backed Reports APIs (PDF & CSV)."""

from __future__ import annotations

import csv
import io
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
from uuid import UUID, uuid4

import pytest
from app.core.config import Settings, get_settings
from app.core.security import create_access_token
from app.db.base import Base
from app.db.models import (
    Incident,
    ProcessingJob,
    Report,
    RiskAssessment,
    SafetyScore,
    User,
    Video,
    Zone,
)
from app.db.session import get_db
from app.main import app
from app.services.report_generator import resolve_report_path
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

TEST_JWT_SECRET = "test-jwt-secret-key-at-least-32-bytes-long!"


@pytest.fixture()
def report_env(tmp_path: Path):
    report_dir = tmp_path / "reports"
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
        database_url="sqlite:///:memory:",
        video_upload_dir=tmp_path / "uploads",
        report_storage_dir=report_dir,
        jwt_secret_key=TEST_JWT_SECRET,
    )

    with session_factory() as db:
        admin = User(
            full_name="Admin User",
            email="admin@constructsafe.test",
            password_hash="$argon2id$placeholder",
            role="ADMIN",
            is_active=True,
        )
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
        db.add_all([admin, officer, viewer])
        db.commit()
        for u in (admin, officer, viewer):
            db.refresh(u)
        tokens = {
            role: create_access_token(user_id=u.id, role=u.role, app_settings=settings)[0]
            for role, u in (("ADMIN", admin), ("SAFETY_OFFICER", officer), ("VIEWER", viewer))
        }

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
            headers = {role: {"Authorization": f"Bearer {tok}"} for role, tok in tokens.items()}
            yield client, session_factory, report_dir, headers
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def _seed_safety_data(session_factory):
    now = datetime(2026, 12, 20, 12, 0, 0, tzinfo=timezone.utc)
    with session_factory() as db:
        zone = Zone(
            zone_id="ZONE_CRANE_01",
            name="Crane Perimeter",
            zone_type="RESTRICTED",
            criticality="HIGH",
            polygon=[[0.0, 0.0], [1.0, 0.0], [1.0, 1.0]],
        )
        video = Video(
            source_filename="north_site.mp4",
            storage_path="internal_north.mp4",
            content_type="video/mp4",
            file_size_bytes=2048,
            site_name="North Ridge",
        )
        job = ProcessingJob(
            video=video,
            status="COMPLETED",
            stage="FINALIZING",
            frames_processed=300,
            coverage_verified=True,
            created_at=now,
            completed_at=now,
        )
        confirmed_inc = Incident(
            source_incident_id="INC-REAL-001",
            video=video,
            job=job,
            zone_pk=zone.id,
            zone_id="ZONE_CRANE_01",
            event_key="VID|NO_HELMET|1|start=1.0",
            event_type="NO_HELMET",
            start_timestamp_sec=1.0,
            confirmed_timestamp_sec=2.0,
            duration_sec=1.0,
            severity="HIGH",
            confidence=0.91,
            evidence_frame_index=45,
            explanation="=SUM(1+1) formula test explanation",
            confirmation_status="CONFIRMED",
            status="OPEN",
            created_at=now,
        )
        unconfirmed_inc = Incident(
            source_incident_id="INC-UNCONF-002",
            video=video,
            job=job,
            zone_id="ZONE_CRANE_01",
            event_key="VID|NO_VEST|2|start=3.0",
            event_type="NO_VEST",
            start_timestamp_sec=3.0,
            confirmed_timestamp_sec=4.0,
            duration_sec=1.0,
            severity="CRITICAL",
            confidence=0.55,
            explanation="Unconfirmed candidate must never appear in reports.",
            confirmation_status="DISMISSED_FALSE_POSITIVE",
            status="OPEN",
            created_at=now,
        )
        verified_score = SafetyScore(
            video=video,
            job=job,
            assessment_scope="video",
            scope_id="VID",
            score=82.5,
            status="CALCULATED",
            coverage_verified=True,
            incident_count=1,
            component_penalties={},
            score_version="0.1-provisional",
            explanation="Verified score.",
            created_at=now,
        )
        insuff_score = SafetyScore(
            video=video,
            job=job,
            assessment_scope="zone",
            scope_id="ZONE_CRANE_01",
            score=None,
            status="INSUFFICIENT_COVERAGE",
            coverage_verified=False,
            incident_count=0,
            component_penalties={},
            score_version="0.1-provisional",
            explanation="Withheld score.",
            created_at=now,
        )
        verified_risk = RiskAssessment(
            video=video,
            job=job,
            zone_pk=zone.id,
            zone_ref="ZONE_CRANE_01",
            risk_level="HIGH",
            risk_score=6.0,
            incident_count=1,
            severity_weighted_count=6.0,
            contributors=["NO_HELMET"],
            coverage_verified=True,
            created_at=now,
        )
        db.add_all([zone, video, job, confirmed_inc, unconfirmed_inc, verified_score, insuff_score, verified_risk])
        db.commit()
        return {"video_id": str(video.id), "zone_id": zone.zone_id}


def test_rbac_permissions_and_unauthenticated_access(report_env) -> None:
    client, _sf, _dir, headers = report_env

    # Unauthenticated rejected on all endpoints
    assert client.post("/api/v1/reports", json={"report_type": "SAFETY_SUMMARY"}).status_code == 401
    assert client.get("/api/v1/reports").status_code == 401
    assert client.get(f"/api/v1/reports/{uuid4()}").status_code == 401
    assert client.get(f"/api/v1/reports/{uuid4()}/download").status_code == 401

    # VIEWER cannot generate reports
    forbidden = client.post(
        "/api/v1/reports",
        json={"report_type": "SAFETY_SUMMARY"},
        headers=headers["VIEWER"],
    )
    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == "FORBIDDEN"

    # SAFETY_OFFICER and ADMIN can generate; VIEWER can read & download
    created = client.post(
        "/api/v1/reports",
        json={"report_type": "SAFETY_SUMMARY", "output_format": "PDF"},
        headers=headers["SAFETY_OFFICER"],
    )
    assert created.status_code == 201
    report_id = created.json()["report_id"]

    assert client.get("/api/v1/reports", headers=headers["VIEWER"]).status_code == 200
    assert client.get(f"/api/v1/reports/{report_id}", headers=headers["VIEWER"]).status_code == 200
    dl = client.get(f"/api/v1/reports/{report_id}/download", headers=headers["VIEWER"])
    assert dl.status_code == 200
    assert dl.content.startswith(b"%PDF-")


def test_empty_dataset_produces_valid_pdf_with_no_data_coverage(report_env) -> None:
    client, _sf, _dir, headers = report_env

    resp = client.post(
        "/api/v1/reports",
        json={"report_type": "SAFETY_SUMMARY", "output_format": "PDF"},
        headers=headers["ADMIN"],
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["status"] == "COMPLETED"
    assert body["coverage_status"] == "NO_DATA"
    assert body["record_count"] == 0
    assert body["download_url"] == f"/api/v1/reports/{body['report_id']}/download"
    assert "storage_filename" not in body

    dl = client.get(body["download_url"], headers=headers["ADMIN"])
    assert dl.status_code == 200
    assert dl.headers["content-type"].startswith("application/pdf")
    assert "attachment" in dl.headers.get("content-disposition", "").lower()
    assert dl.content.startswith(b"%PDF-")
    assert dl.content.rstrip().endswith(b"%%EOF")


def test_csv_incident_report_excludes_unconfirmed_and_neutralizes_formulas(report_env) -> None:
    client, sf, _dir, headers = report_env
    seeded = _seed_safety_data(sf)

    resp = client.post(
        "/api/v1/reports",
        json={
            "report_type": "INCIDENT_ANALYSIS",
            "output_format": "CSV",
            "site_name": "North Ridge",
            "severity": "HIGH",
            "video_id": seeded["video_id"],
            "date_from": "2026-12-01",
            "date_to": "2026-12-31",
        },
        headers=headers["ADMIN"],
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["record_count"] == 1
    assert body["coverage_status"] == "PARTIAL_COVERAGE"

    dl = client.get(body["download_url"], headers=headers["ADMIN"])
    assert dl.status_code == 200
    assert "text/csv" in dl.headers["content-type"]
    rows = list(csv.DictReader(io.StringIO(dl.text)))
    assert len(rows) == 1
    assert rows[0]["source_incident_id"] == "INC-REAL-001"
    assert rows[0]["evidence_ref"] == "frame:45"
    # Formula injection neutralized with leading apostrophe
    assert rows[0]["explanation"].startswith("'=SUM")
    assert "INC-UNCONF-002" not in dl.text


def test_zone_risk_and_video_processing_reports_in_both_formats(report_env) -> None:
    client, sf, _dir, headers = report_env
    _seed_safety_data(sf)

    zr_csv = client.post(
        "/api/v1/reports",
        json={"report_type": "ZONE_RISK_ASSESSMENT", "output_format": "CSV"},
        headers=headers["SAFETY_OFFICER"],
    )
    assert zr_csv.status_code == 201
    zr_dl = client.get(zr_csv.json()["download_url"], headers=headers["ADMIN"])
    zr_rows = list(csv.DictReader(io.StringIO(zr_dl.text)))
    assert len(zr_rows) == 1
    assert zr_rows[0]["zone_id"] == "ZONE_CRANE_01"
    assert zr_rows[0]["risk_level"] == "HIGH"

    vp_pdf = client.post(
        "/api/v1/reports",
        json={"report_type": "VIDEO_PROCESSING", "output_format": "PDF"},
        headers=headers["ADMIN"],
    )
    assert vp_pdf.status_code == 201
    assert vp_pdf.json()["record_count"] == 1
    vp_dl = client.get(vp_pdf.json()["download_url"], headers=headers["VIEWER"])
    assert vp_dl.status_code == 200
    assert vp_dl.content.startswith(b"%PDF-")

    # Summary CSV preserves ppe_compliance_available=False
    sum_csv = client.post(
        "/api/v1/reports",
        json={"report_type": "SAFETY_SUMMARY", "output_format": "CSV"},
        headers=headers["ADMIN"],
    )
    assert sum_csv.status_code == 201
    sum_text = client.get(sum_csv.json()["download_url"], headers=headers["ADMIN"]).text
    assert "ppe_compliance_available,False" in sum_text
    assert "average_verified_safety_score,82.5" in sum_text


def test_invalid_filters_return_422(report_env) -> None:
    client, _sf, _dir, headers = report_env

    for bad_payload in (
        {"report_type": "UNKNOWN_TYPE"},
        {"report_type": "SAFETY_SUMMARY", "output_format": "DOCX"},
        {"report_type": "SAFETY_SUMMARY", "date_from": "2026-12-20", "date_to": "2026-12-10"},
        {"report_type": "INCIDENT_ANALYSIS", "severity": "EXTREME"},
        {"report_type": "INCIDENT_ANALYSIS", "video_id": "not-a-uuid"},
    ):
        resp = client.post("/api/v1/reports", json=bad_payload, headers=headers["ADMIN"])
        assert resp.status_code == 422, f"Expected 422 for {bad_payload}, got {resp.status_code}"


def test_path_traversal_protection(report_env, tmp_path: Path) -> None:
    client, sf, report_dir, headers = report_env
    report_dir.mkdir(parents=True, exist_ok=True)

    for bad_name in ("../secret.pdf", r"..\..\secret.csv", "a/b.pdf", "bad.txt", "abc\x00.pdf"):
        with pytest.raises(ValueError):
            resolve_report_path(report_dir, bad_name)

    # Even if a DB row is tampered with, download endpoint rejects it safely.
    tampered_id = uuid4()
    with sf() as db:
        db.add(
            Report(
                id=tampered_id,
                report_type="SAFETY_SUMMARY",
                output_format="PDF",
                title="Tampered",
                status="COMPLETED",
                filters={},
                storage_filename="../escape.pdf",
                record_count=0,
                coverage_status="NO_DATA",
            )
        )
        db.commit()

    dl = client.get(f"/api/v1/reports/{tampered_id}/download", headers=headers["ADMIN"])
    assert dl.status_code == 400
    assert dl.json()["error"]["code"] == "INVALID_REPORT_PATH"


def test_failed_generation_persists_failed_row_and_blocks_download(report_env) -> None:
    client, sf, _dir, headers = report_env

    with patch(
        "app.api.v1.reports.generate_and_store_report",
        side_effect=RuntimeError("simulated disk error"),
    ):
        resp = client.post(
            "/api/v1/reports",
            json={"report_type": "SAFETY_SUMMARY", "output_format": "PDF"},
            headers=headers["ADMIN"],
        )

    assert resp.status_code == 500
    assert resp.json()["error"]["code"] == "REPORT_GENERATION_FAILED"
    report_id = UUID(resp.json()["error"]["details"]["report_id"])

    with sf() as db:
        row = db.get(Report, report_id)
        assert row is not None
        assert row.status == "FAILED"
        assert row.storage_filename is None
        assert "simulated disk error" not in (row.error_message or "")

    dl = client.get(f"/api/v1/reports/{report_id}/download", headers=headers["ADMIN"])
    assert dl.status_code == 409
    assert dl.json()["error"]["code"] == "REPORT_NOT_READY"


def test_history_filtering_and_pagination(report_env) -> None:
    client, _sf, _dir, headers = report_env
    client.post(
        "/api/v1/reports",
        json={"report_type": "SAFETY_SUMMARY", "output_format": "PDF"},
        headers=headers["ADMIN"],
    )
    client.post(
        "/api/v1/reports",
        json={"report_type": "INCIDENT_ANALYSIS", "output_format": "CSV"},
        headers=headers["SAFETY_OFFICER"],
    )

    page = client.get("/api/v1/reports?limit=1&offset=0", headers=headers["VIEWER"]).json()
    assert page["total"] == 2
    assert len(page["items"]) == 1

    csv_only = client.get("/api/v1/reports?output_format=CSV", headers=headers["VIEWER"]).json()
    assert csv_only["total"] == 1
    assert csv_only["items"][0]["report_type"] == "INCIDENT_ANALYSIS"


def test_reports_sql_migration_runs_cleanly_on_disposable_sqlite() -> None:
    sql_path = Path(__file__).resolve().parents[1] / "migrations" / "002_create_reports_table.sql"
    sql = sql_path.read_text(encoding="utf-8")
    conn = sqlite3.connect(":memory:")
    try:
        conn.execute("CREATE TABLE users (id VARCHAR(36) PRIMARY KEY)")
        conn.execute("INSERT INTO users (id) VALUES ('u1')")
        conn.executescript(sql)
        assert conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM reports").fetchone()[0] == 0
    finally:
        conn.close()
