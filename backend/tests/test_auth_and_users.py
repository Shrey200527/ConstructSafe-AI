"""Tests for Argon2id + JWT authentication, RBAC permissions, and user management."""

from __future__ import annotations

import sqlite3
from datetime import timedelta
from pathlib import Path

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

TEST_JWT_SECRET = "test-jwt-secret-key-at-least-32-bytes-long!"
VALID_POLYGON = [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]]


@pytest.fixture()
def auth_env(tmp_path: Path):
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
        worker_api_token="separate-worker-secret",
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
            yield client, session_factory, settings
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def _seed_user(
    sf,
    *,
    email: str,
    password: str = "StrongPass123!",
    role: str = "ADMIN",
    is_active: bool = True,
    full_name: str = "Test User",
) -> User:
    pw_hash = hash_password(password)
    assert pw_hash.startswith("$argon2id$")
    assert password not in pw_hash
    with sf() as db:
        user = User(
            full_name=full_name,
            email=email,
            password_hash=pw_hash,
            role=role,
            is_active=is_active,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return user


def _login_headers(client: TestClient, email: str, password: str = "StrongPass123!") -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_login_me_logout_and_no_password_hash_exposed(auth_env) -> None:
    client, sf, _settings = auth_env
    _seed_user(sf, email="admin@constructsafe.test", role="ADMIN")

    resp = client.post(
        "/api/v1/auth/login",
        json={"email": "ADMIN@constructsafe.test", "password": "StrongPass123!"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] > 0
    assert "password_hash" not in body["user"]
    assert body["user"]["last_login_at"] is not None

    headers = {"Authorization": f"Bearer {body['access_token']}"}
    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["role"] == "ADMIN"
    assert "password_hash" not in me.json()

    out = client.post("/api/v1/auth/logout")
    assert out.status_code == 200


def test_invalid_credentials_and_inactive_user_rejected(auth_env) -> None:
    client, sf, _settings = auth_env
    _seed_user(sf, email="active@test.com", role="VIEWER", is_active=True)
    _seed_user(sf, email="inactive@test.com", role="VIEWER", is_active=False)

    unknown = client.post("/api/v1/auth/login", json={"email": "none@test.com", "password": "x"})
    wrong = client.post("/api/v1/auth/login", json={"email": "active@test.com", "password": "bad"})
    inactive = client.post("/api/v1/auth/login", json={"email": "inactive@test.com", "password": "StrongPass123!"})

    assert unknown.status_code == 401
    assert wrong.status_code == 401
    assert inactive.status_code == 401
    # Generic message prevents user enumeration.
    assert unknown.json()["error"]["message"] == wrong.json()["error"]["message"]
    assert wrong.json()["error"]["message"] == inactive.json()["error"]["message"]


def test_expired_and_invalid_signature_jwt_rejected(auth_env) -> None:
    client, sf, settings = auth_env
    user = _seed_user(sf, email="u@test.com", role="ADMIN")

    expired, _ = create_access_token(
        user_id=user.id,
        role=user.role,
        app_settings=settings,
        expires_delta=timedelta(seconds=-5),
    )
    resp = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "TOKEN_EXPIRED"

    bad_settings = settings.model_copy(update={"jwt_secret_key": "different-signing-key-1234567890-ok"})
    forged, _ = create_access_token(
        user_id=user.id,
        role="ADMIN",
        app_settings=bad_settings,
    )
    resp2 = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {forged}"})
    assert resp2.status_code == 401
    assert resp2.json()["error"]["code"] == "UNAUTHORIZED"


def test_user_management_duplicate_email_and_last_admin_protection(auth_env) -> None:
    client, sf, _settings = auth_env
    admin = _seed_user(sf, email="admin@test.com", role="ADMIN")
    headers = _login_headers(client, "admin@test.com")

    created = client.post(
        "/api/v1/users",
        json={
            "full_name": "Officer One",
            "email": "officer@test.com",
            "password": "OfficerPassword1!",
            "role": "SAFETY_OFFICER",
        },
        headers=headers,
    )
    assert created.status_code == 201
    assert "password_hash" not in created.json()

    dup = client.post(
        "/api/v1/users",
        json={
            "full_name": "Dup",
            "email": "officer@test.com",
            "password": "OfficerPassword1!",
            "role": "VIEWER",
        },
        headers=headers,
    )
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "DUPLICATE_EMAIL"

    # Cannot deactivate or demote the last active admin.
    deact = client.patch(
        f"/api/v1/users/{admin.id}/status",
        json={"is_active": False},
        headers=headers,
    )
    assert deact.status_code == 409
    assert deact.json()["error"]["code"] == "LAST_ADMIN_PROTECTED"

    demote = client.patch(
        f"/api/v1/users/{admin.id}",
        json={"role": "VIEWER"},
        headers=headers,
    )
    assert demote.status_code == 409
    assert demote.json()["error"]["code"] == "LAST_ADMIN_PROTECTED"


def test_rbac_matrix_viewer_officer_and_worker_separation(auth_env) -> None:
    client, sf, _settings = auth_env
    _seed_user(sf, email="officer@test.com", role="SAFETY_OFFICER")
    _seed_user(sf, email="viewer@test.com", role="VIEWER")

    officer_headers = _login_headers(client, "officer@test.com")
    viewer_headers = _login_headers(client, "viewer@test.com")

    # Non-admins cannot access /users.
    assert client.get("/api/v1/users", headers=officer_headers).status_code == 403
    assert client.get("/api/v1/users", headers=viewer_headers).status_code == 403

    # Officer can create zone; viewer cannot.
    zone_payload = {
        "zone_id": "Z_RBAC_1",
        "name": "RBAC Zone",
        "zone_type": "RESTRICTED",
        "criticality": "HIGH",
        "polygon": VALID_POLYGON,
    }
    assert client.post("/api/v1/zones", json=zone_payload, headers=viewer_headers).status_code == 403
    assert client.post("/api/v1/zones", json=zone_payload, headers=officer_headers).status_code == 201

    # Both can read zones & analytics.
    assert client.get("/api/v1/zones", headers=viewer_headers).status_code == 200
    assert client.get("/api/v1/analytics/summary", headers=viewer_headers).status_code == 200

    # Browser JWT must NOT unlock worker endpoints.
    worker_attempt = client.post(
        "/api/v1/jobs/00000000-0000-0000-0000-000000000001/status",
        json={"status": "RUNNING"},
        headers=officer_headers,
    )
    assert worker_attempt.status_code == 401


def test_users_sql_migration_runs_cleanly_on_disposable_sqlite(tmp_path: Path) -> None:
    sql_path = Path(__file__).resolve().parents[1] / "migrations" / "001_create_users_table.sql"
    sql = sql_path.read_text(encoding="utf-8")
    db_path = tmp_path / "migration_test.db"

    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute("CREATE TABLE existing_table (id INTEGER PRIMARY KEY)")
        conn.execute("INSERT INTO existing_table (id) VALUES (1)")
        conn.executescript(sql)
        tables = {
            row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        assert "users" in tables
        assert "existing_table" in tables
        assert conn.execute("SELECT COUNT(*) FROM existing_table").fetchone()[0] == 1
    finally:
        conn.close()
