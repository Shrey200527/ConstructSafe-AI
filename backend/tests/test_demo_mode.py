"""Tests for temporary, non-production DEMO_MODE authentication bypass."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import pytest
from app.core.config import Settings, get_settings
from app.core.security import hash_password
from app.db.base import Base
from app.db.models import User
from app.db.session import get_db
from app.main import app
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

VALID_MP4_BYTES = b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isomiso2mp41" + b"\x00" * 64
TEST_JWT_SECRET = "test-jwt-secret-key-at-least-32-bytes-long!"
TEST_WORKER_TOKEN = "demo-test-worker-token-secret"


def _make_client(tmp_path: Path, *, demo_mode: bool, app_env: str = "development"):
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
        app_env=app_env,
        demo_mode=demo_mode,
        database_url="sqlite:///:memory:",
        video_upload_dir=tmp_path / "uploads",
        report_storage_dir=tmp_path / "reports",
        jwt_secret_key=TEST_JWT_SECRET,
        worker_api_token=TEST_WORKER_TOKEN,
    )

    def _override_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = lambda: settings
    return engine, session_factory, TestClient(app, raise_server_exceptions=False)


def test_demo_mode_rejected_in_production_settings() -> None:
    with pytest.raises(ValidationError, match="DEMO_MODE cannot be enabled"):
        Settings(app_env="production", demo_mode=True)


def test_demo_mode_allows_safety_officer_ops_without_jwt_and_blocks_admin_and_worker(
    tmp_path: Path,
) -> None:
    engine, session_factory, client = _make_client(tmp_path, demo_mode=True)
    try:
        with client:
            # GET /api/v1/auth/me returns synthetic DemoPrincipal without 500 or fake DB rows
            demo_me = client.get("/api/v1/auth/me")
            assert demo_me.status_code == 200, demo_me.text
            demo_body = demo_me.json()
            assert demo_body == {
                "id": None,
                "full_name": "Demo Safety Officer",
                "email": "demo@constructsafe.local",
                "role": "SAFETY_OFFICER",
                "is_active": True,
                "is_demo": True,
                "last_login_at": None,
                "created_at": None,
                "updated_at": None,
            }

            # Video upload + job retrieval work without browser JWT
            up = client.post(
                "/api/v1/videos",
                files={"file": ("demo.mp4", VALID_MP4_BYTES, "video/mp4")},
            )
            assert up.status_code == 202, up.text
            job_id = up.json()["job_id"]
            assert client.get(f"/api/v1/jobs/{job_id}").status_code == 200
            assert client.get("/api/v1/incidents").status_code == 200

            # Zone CRUD works for SAFETY_OFFICER demo identity
            zr = client.post(
                "/api/v1/zones",
                json={
                    "zone_id": "DEMO_Z1",
                    "name": "Demo Zone",
                    "zone_type": "RESTRICTED",
                    "criticality": "HIGH",
                    "polygon": [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]],
                },
            )
            assert zr.status_code == 201, zr.text
            assert client.get("/api/v1/zones").status_code == 200
            assert client.get("/api/v1/analytics/summary").status_code == 200

            # Report generation works with nullable generated_by_user_id and no fake user rows
            rep = client.post(
                "/api/v1/reports",
                json={"report_type": "SAFETY_SUMMARY", "output_format": "PDF"},
            )
            assert rep.status_code == 201, rep.text
            assert rep.json()["generated_by_user_id"] is None
            dl = client.get(rep.json()["download_url"])
            assert dl.status_code == 200 and dl.content.startswith(b"%PDF-")

            # ADMIN-only user management MUST remain forbidden (403)
            assert client.get("/api/v1/users").status_code == 403
            assert (
                client.post(
                    "/api/v1/users",
                    json={
                        "full_name": "Evil",
                        "email": "evil@example.test",
                        "password": "StrongPassword1!",
                        "role": "ADMIN",
                    },
                ).status_code
                == 403
            )

            # Worker-only endpoints MUST remain protected by WORKER_API_TOKEN (401)
            assert (
                client.post(f"/api/v1/jobs/{job_id}/status", json={"status": "RUNNING"}).status_code
                == 401
            )
            assert (
                client.post(
                    f"/api/v1/jobs/{job_id}/status",
                    json={"status": "RUNNING"},
                    headers={"X-Worker-Token": TEST_WORKER_TOKEN},
                ).status_code
                == 200
            )

            # Normal login still works when real user exists
            with session_factory() as db:
                assert db.query(User).count() == 0
                db.add(
                    User(
                        full_name="Real Admin",
                        email="admin@constructsafe.test",
                        password_hash=hash_password("StrongPass123!"),
                        role="ADMIN",
                        is_active=True,
                    )
                )
                db.commit()
            login = client.post(
                "/api/v1/auth/login",
                json={"email": "admin@constructsafe.test", "password": "StrongPass123!"},
            )
            assert login.status_code == 200
            token = login.json()["access_token"]
            real_me = client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert real_me.status_code == 200, real_me.text
            real_body = real_me.json()
            assert real_body["id"] is not None
            assert real_body["role"] == "ADMIN"
            assert real_body["created_at"] is not None
            assert real_body["updated_at"] is not None
            assert real_body["last_login_at"] is not None
            assert "is_demo" not in real_body
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_demo_mode_disabled_rejects_unauthenticated_requests(tmp_path: Path) -> None:
    engine, _sf, client = _make_client(tmp_path, demo_mode=False)
    try:
        with client:
            assert client.get("/api/v1/auth/me").status_code == 401
            assert client.get("/api/v1/incidents").status_code == 401
            assert client.get("/api/v1/zones").status_code == 401
            assert client.get("/api/v1/analytics/summary").status_code == 401
            assert client.get("/api/v1/reports").status_code == 401
            assert client.get(f"/api/v1/jobs/{uuid4()}").status_code == 401
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
