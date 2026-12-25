"""Tests for /api/v1/zones CRUD APIs, polygon validation, and JWT RBAC."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import pytest
from app.core.config import Settings, get_settings
from app.core.security import create_access_token, hash_password
from app.db.base import Base
from app.db.models import User
from app.db.session import get_db
from app.main import app
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

TEST_JWT_SECRET = "test-zones-jwt-secret-key-at-least-32-bytes"
VALID_POLYGON = [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]]


@pytest.fixture()
def zone_env(tmp_path: Path):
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
        officer = User(
            full_name="Safety Officer",
            email="officer@zones.test",
            password_hash=hash_password("StrongPass123!"),
            role="SAFETY_OFFICER",
            is_active=True,
        )
        viewer = User(
            full_name="Viewer",
            email="viewer@zones.test",
            password_hash=hash_password("StrongPass123!"),
            role="VIEWER",
            is_active=True,
        )
        db.add_all([officer, viewer])
        db.commit()
        db.refresh(officer)
        db.refresh(viewer)
        officer_token, _ = create_access_token(
            user_id=officer.id, role=officer.role, app_settings=settings
        )
        viewer_token, _ = create_access_token(
            user_id=viewer.id, role=viewer.role, app_settings=settings
        )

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
            yield (
                client,
                {"Authorization": f"Bearer {officer_token}"},
                {"Authorization": f"Bearer {viewer_token}"},
            )
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def _zone_payload(**overrides) -> dict:
    base = {
        "zone_id": "ZONE_CRANE_01",
        "name": "Crane Perimeter",
        "zone_type": "RESTRICTED",
        "criticality": "HIGH",
        "polygon": VALID_POLYGON,
        "site_name": "Pune Site",
        "is_active": True,
    }
    base.update(overrides)
    return base


def test_create_list_get_update_deactivate_zone(zone_env) -> None:
    client, write_headers, read_headers = zone_env

    created = client.post("/api/v1/zones", json=_zone_payload(), headers=write_headers)
    assert created.status_code == 201, created.text
    body = created.json()
    zone_pk = body["id"]
    assert body["zone_id"] == "ZONE_CRANE_01"
    assert body["is_active"] is True
    assert body["polygon"] == VALID_POLYGON

    listed = client.get("/api/v1/zones?criticality=HIGH&search=crane", headers=read_headers)
    assert listed.status_code == 200
    assert listed.json()["total"] == 1

    detail = client.get(f"/api/v1/zones/{zone_pk}", headers=read_headers)
    assert detail.status_code == 200
    assert detail.json()["name"] == "Crane Perimeter"

    updated = client.patch(
        f"/api/v1/zones/{zone_pk}",
        json={"name": "Tower Crane Zone", "criticality": "CRITICAL"},
        headers=write_headers,
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Tower Crane Zone"

    deactivated = client.delete(f"/api/v1/zones/{zone_pk}", headers=write_headers)
    assert deactivated.status_code == 200
    assert deactivated.json()["is_active"] is False


def test_duplicate_zone_id_returns_409(zone_env) -> None:
    client, write_headers, _read_headers = zone_env
    assert client.post("/api/v1/zones", json=_zone_payload(), headers=write_headers).status_code == 201

    dup = client.post("/api/v1/zones", json=_zone_payload(name="Second Name"), headers=write_headers)
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "DUPLICATE_ZONE_ID"


def test_missing_zone_id_returns_404(zone_env) -> None:
    client, write_headers, read_headers = zone_env
    missing_id = uuid4()
    assert client.get(f"/api/v1/zones/{missing_id}", headers=read_headers).status_code == 404
    assert client.patch(f"/api/v1/zones/{missing_id}", json={"name": "X"}, headers=write_headers).status_code == 404
    assert client.delete(f"/api/v1/zones/{missing_id}", headers=write_headers).status_code == 404


@pytest.mark.parametrize(
    "bad_polygon",
    [
        [[0.1, 0.1], [0.9, 0.1]],
        [[0.1, 0.1], [0.9, 0.1], [0.5]],
        [[-0.1, 0.1], [0.9, 0.1], [0.5, 0.9]],
        [[0.1, 0.1], [1.2, 0.1], [0.5, 0.9]],
        [[0.2, 0.2], [0.2, 0.2], [0.8, 0.8]],
        [[0.1, 0.5], [0.5, 0.5], [0.9, 0.5]],
        [[0.1, 0.1], [0.9, 0.9], [0.9, 0.1], [0.1, 0.9]],
    ],
)
def test_invalid_polygons_rejected_with_422(zone_env, bad_polygon) -> None:
    client, write_headers, _read_headers = zone_env
    resp = client.post("/api/v1/zones", json=_zone_payload(polygon=bad_polygon), headers=write_headers)
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"


def test_invalid_request_bodies_rejected(zone_env) -> None:
    client, write_headers, _read_headers = zone_env
    assert client.post("/api/v1/zones", json=_zone_payload(zone_id="   "), headers=write_headers).status_code == 422
    assert client.post("/api/v1/zones", json=_zone_payload(criticality="EXTREME"), headers=write_headers).status_code == 422
    created = client.post("/api/v1/zones", json=_zone_payload(), headers=write_headers).json()
    assert client.patch(f"/api/v1/zones/{created['id']}", json={}, headers=write_headers).status_code == 422


def test_zone_rbac_requires_auth_and_blocks_viewer_writes(zone_env) -> None:
    client, write_headers, read_headers = zone_env
    created = client.post("/api/v1/zones", json=_zone_payload(), headers=write_headers).json()
    zone_pk = created["id"]

    assert client.get("/api/v1/zones").status_code == 401
    assert client.get("/api/v1/zones", headers=read_headers).status_code == 200
    assert client.post("/api/v1/zones", json=_zone_payload(zone_id="Z2"), headers=read_headers).status_code == 403
    assert client.patch(f"/api/v1/zones/{zone_pk}", json={"name": "Nope"}, headers=read_headers).status_code == 403
    assert client.delete(f"/api/v1/zones/{zone_pk}", headers=read_headers).status_code == 403
