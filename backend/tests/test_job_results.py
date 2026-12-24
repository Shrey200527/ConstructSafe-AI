"""Tests for provisional POST /api/v1/jobs/{job_id}/results and /status endpoints."""

from __future__ import annotations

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
    RiskAssessment,
    SafetyScore,
    User,
    Video,
    Zone,
)
from app.db.session import get_db
from app.main import app
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool


TEST_WORKER_TOKEN = "test-worker-secret-token"
AUTH_HEADERS = {"X-Worker-Token": TEST_WORKER_TOKEN}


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
        worker_api_token=TEST_WORKER_TOKEN,
        jwt_secret_key="test-jwt-secret-key-at-least-32-bytes-long!",
    )

    with TestingSessionLocal() as db:
        viewer = User(
            full_name="Job Viewer",
            email="viewer@constructsafe.test",
            password_hash="$argon2id$placeholder",
            role="VIEWER",
            is_active=True,
        )
        db.add(viewer)
        db.commit()
        db.refresh(viewer)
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
            client.user_headers = {"Authorization": f"Bearer {viewer_token}"}  # type: ignore[attr-defined]
            yield client, TestingSessionLocal
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def _seed_job(session_factory, *, status: str = "RUNNING") -> dict[str, UUID | str]:
    """Seed one video, one processing job, and one configured zone."""
    with session_factory() as db:
        video = Video(
            source_filename="site.mp4",
            storage_path="internal.mp4",
            content_type="video/mp4",
            file_size_bytes=1024,
        )
        job = ProcessingJob(video=video, status=status)
        zone = Zone(
            zone_id="ZONE_CRANE_01",
            name="Crane Perimeter",
            zone_type="RESTRICTED",
            criticality="HIGH",
            polygon=[[0.0, 0.0], [1.0, 0.0], [1.0, 1.0]],
        )
        db.add_all([video, job, zone])
        db.commit()
        return {
            "video_id": video.id,
            "job_id": job.id,
            "zone_id": zone.id,
            "zone_ref": zone.zone_id,
        }


def _incident_payload(**overrides) -> dict:
    base = {
        "incident_id": "INC-AAA000000001",
        "event_key": "VID_X|RESTRICTED_ZONE_INTRUSION|17|ZONE_CRANE_01|start=1.000",
        "video_id": "VID_FREE_FORM_STRING",
        "event_type": "RESTRICTED_ZONE_INTRUSION",
        "track_id": 17,
        "zone_id": "ZONE_CRANE_01",
        "start_timestamp_sec": 1.0,
        "confirmed_timestamp_sec": 2.2,
        "duration_sec": 1.2,
        "severity": "HIGH",
        "confidence": 0.9,
        "evidence_frame_index": 66,
        "explanation": "RESTRICTED_ZONE_INTRUSION confirmed after 4 observations.",
        "factors": {"zone_name": "Crane Perimeter"},
        "status": "OPEN",
    }
    base.update(overrides)
    return base


def _insufficient_score() -> dict:
    return {
        "score": None,
        "status": "INSUFFICIENT_COVERAGE",
        "assessment_scope": "video",
        "scope_id": "VID_FREE_FORM_STRING",
        "incident_count": 0,
        "component_penalties": {
            "ppe_penalty": 0.0,
            "zone_penalty": 0.0,
            "proximity_penalty": 0.0,
            "behavior_penalty": 0.0,
            "recurrence_penalty": 0.0,
        },
        "score_version": "0.1-provisional",
        "explanation": "A score is withheld until adequate coverage is confirmed.",
    }


def _calculated_score(incident_count: int = 2) -> dict:
    return {
        "score": 88.0,
        "status": "CALCULATED",
        "assessment_scope": "video",
        "scope_id": "VID_FREE_FORM_STRING",
        "incident_count": incident_count,
        "component_penalties": {"zone_penalty": 12.0},
        "score_version": "0.1-provisional",
        "explanation": "Calculated score.",
    }


def _risk_row(zone_id: str = "ZONE_CRANE_01", level: str = "HIGH") -> dict:
    insufficient = level == "INSUFFICIENT_DATA"
    return {
        "zone_id": zone_id,
        "risk_level": level,
        "risk_score": None if insufficient else 6.0,
        "incident_count": 0 if insufficient else 2,
        "severity_weighted_count": None if insufficient else 6.0,
        "contributors": ["test contributor"],
        "method": "RULE_BASED_RECURRENT_RISK",
    }


def _results_payload(
    incidents: list[dict] | None = None,
    *,
    coverage_verified: bool = False,
    frames_processed: int = 120,
    score: dict | None = None,
    risks: list[dict] | None = None,
    **envelope_overrides,
) -> dict:
    return {
        "coverage_verified": coverage_verified,
        "frames_processed": frames_processed,
        "window_start_sec": None,
        "window_end_sec": None,
        "final_timestamp_sec": 40.0,
        "model_name": "yolo-test",
        "model_version": "v1",
        "pipeline_version": "si-0.1",
        "result": {
            "video_id": "VID_FREE_FORM_STRING",
            "incidents": incidents if incidents is not None else [_incident_payload()],
            "safety_score": score if score is not None else _insufficient_score(),
            "risk_assessments": (
                risks
                if risks is not None
                else [_risk_row(zone_id="ALL", level="INSUFFICIENT_DATA")]
            ),
        },
        **envelope_overrides,
    }


def _post_results(client: TestClient, job_id, payload: dict):
    return client.post(
        f"/api/v1/jobs/{job_id}/results",
        json=payload,
        headers=AUTH_HEADERS,
    )


# ---------------------------------------------------------------------------
# Results ingestion
# ---------------------------------------------------------------------------


def test_submit_results_persists_incidents_score_risks_and_completes_job(test_env) -> None:
    client, session_factory = test_env
    seeded = _seed_job(session_factory)

    resp = _post_results(
        client,
        seeded["job_id"],
        _results_payload(
            coverage_verified=True,
            score=_calculated_score(incident_count=2),
            incidents=[
                _incident_payload(),
                _incident_payload(
                    incident_id="INC-BBB000000002",
                    event_key="VID_X:NO_HELMET:9|start=5.000",
                    event_type="NO_HELMET",
                    track_id="9",
                    zone_id=None,
                    severity="MEDIUM",
                    confidence=0.8,
                ),
            ],
            risks=[
                _risk_row(zone_id="ZONE_CRANE_01"),
                _risk_row(zone_id="UNASSIGNED"),
                _risk_row(zone_id="ALL", level="INSUFFICIENT_DATA"),
            ],
        ),
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "COMPLETED"
    assert body["incidents_created"] == 2
    assert body["incidents_skipped_duplicates"] == 0
    assert body["replayed"] is False
    assert body["completed_at"].endswith("Z")
    assert len(body["risk_assessment_ids"]) == 3
    assert body["safety_score_id"] is not None

    with session_factory() as db:
        job = db.get(ProcessingJob, seeded["job_id"])
        assert job.status == "COMPLETED"
        assert job.coverage_verified is True
        assert job.frames_processed == 120
        assert job.completed_at is not None
        assert job.model_name == "yolo-test"
        assert job.model_version == "v1"
        assert job.pipeline_version == "si-0.1"

        incidents = db.execute(
            select(Incident).where(Incident.job_id == seeded["job_id"])
        ).scalars().all()
        assert len(incidents) == 2
        first = next(i for i in incidents if i.event_type == "RESTRICTED_ZONE_INTRUSION")
        # Canonical video UUID comes from the job, never the payload string.
        assert first.video_id == seeded["video_id"]
        assert first.source_incident_id == "INC-AAA000000001"
        assert first.zone_pk == seeded["zone_id"]
        assert first.zone_id == "ZONE_CRANE_01"
        assert first.confirmation_status == "CONFIRMED"
        assert first.status == "OPEN"
        assert first.track_id == "17"
        helmet = next(i for i in incidents if i.event_type == "NO_HELMET")
        assert helmet.zone_id is None and helmet.zone_pk is None
        assert helmet.track_id == "9"

        scores = db.execute(
            select(SafetyScore).where(SafetyScore.job_id == seeded["job_id"])
        ).scalars().all()
        assert len(scores) == 1
        assert scores[0].score == 88.0
        assert scores[0].status == "CALCULATED"
        assert scores[0].coverage_verified is True
        assert scores[0].video_id == seeded["video_id"]

        risks = db.execute(
            select(RiskAssessment)
            .where(RiskAssessment.job_id == seeded["job_id"])
            .order_by(RiskAssessment.zone_ref)
        ).scalars().all()
        assert len(risks) == 3
        by_ref = {r.zone_ref: r for r in risks}
        assert by_ref["ZONE_CRANE_01"].zone_pk == seeded["zone_id"]
        assert by_ref["ZONE_CRANE_01"].risk_score == 6.0
        # Sentinel values preserved verbatim without fake zone rows.
        assert by_ref["ALL"].zone_ref == "ALL"
        assert by_ref["ALL"].zone_pk is None
        assert by_ref["ALL"].risk_level == "INSUFFICIENT_DATA"
        assert by_ref["UNASSIGNED"].zone_pk is None

        zone_count = db.execute(select(Zone)).scalars().all()
        assert len(zone_count) == 1  # No zones were invented.


def test_calculated_score_requires_coverage_verified(test_env) -> None:
    client, session_factory = test_env
    seeded = _seed_job(session_factory)

    resp = _post_results(
        client,
        seeded["job_id"],
        _results_payload(score=_calculated_score(), coverage_verified=False),
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"

    resp_ok = _post_results(
        client,
        seeded["job_id"],
        _results_payload(score=_calculated_score(), coverage_verified=True),
    )
    assert resp_ok.status_code == 200

    with session_factory() as db:
        job = db.get(ProcessingJob, seeded["job_id"])
        assert job.coverage_verified is True
        score = db.execute(select(SafetyScore)).scalar_one()
        assert score.score == 88.0
        assert score.status == "CALCULATED"
        assert score.coverage_verified is True


def test_duplicate_event_key_skipped_and_counted(test_env) -> None:
    client, session_factory = test_env
    seeded = _seed_job(session_factory)

    # Pre-existing incident for the same video + event_key (e.g. earlier job run).
    with session_factory() as db:
        db.add(
            Incident(
                source_incident_id="INC-OLD000000000",
                video_id=seeded["video_id"],
                job_id=seeded["job_id"],
                event_key="VID_X|RESTRICTED_ZONE_INTRUSION|17|ZONE_CRANE_01|start=1.000",
                event_type="RESTRICTED_ZONE_INTRUSION",
                start_timestamp_sec=1.0,
                confirmed_timestamp_sec=2.0,
                duration_sec=1.0,
                severity="HIGH",
                confidence=0.9,
                explanation="Earlier run.",
                factors={},
                confirmation_status="CONFIRMED",
                status="OPEN",
            )
        )
        db.commit()

    resp = _post_results(client, seeded["job_id"], _results_payload())
    assert resp.status_code == 200
    body = resp.json()
    assert body["incidents_created"] == 0
    assert body["incidents_skipped_duplicates"] == 1

    with session_factory() as db:
        rows = db.execute(select(Incident)).scalars().all()
        assert len(rows) == 1  # Duplicate was skipped, not duplicated or fatal.


def test_repeated_submission_is_idempotent_replay(test_env) -> None:
    client, session_factory = test_env
    seeded = _seed_job(session_factory)

    first = _post_results(client, seeded["job_id"], _results_payload())
    assert first.status_code == 200
    assert first.json()["incidents_created"] == 1

    second = _post_results(client, seeded["job_id"], _results_payload())
    assert second.status_code == 200
    body = second.json()
    assert body["replayed"] is True
    assert body["incidents_created"] == 0
    assert body["incidents_skipped_duplicates"] == 1
    assert body["status"] == "COMPLETED"

    with session_factory() as db:
        assert len(db.execute(select(Incident)).scalars().all()) == 1
        assert len(db.execute(select(SafetyScore)).scalars().all()) == 1
        assert len(db.execute(select(RiskAssessment)).scalars().all()) == 1


def test_missing_job_returns_404_envelope(test_env) -> None:
    client, _session_factory = test_env
    resp = _post_results(client, uuid4(), _results_payload())
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "JOB_NOT_FOUND"


def test_terminal_failed_job_rejects_results(test_env) -> None:
    client, session_factory = test_env
    seeded = _seed_job(session_factory, status="FAILED")

    resp = _post_results(client, seeded["job_id"], _results_payload())
    assert resp.status_code == 409
    body = resp.json()
    assert body["error"]["code"] == "JOB_INVALID_STATE"
    assert body["error"]["details"]["status"] == "FAILED"


def test_persistence_failure_rolls_back_everything(test_env) -> None:
    client, session_factory = test_env
    seeded = _seed_job(session_factory)

    def _boom(self, session=None):
        raise RuntimeError("simulated commit failure")

    with patch.object(Session, "commit", _boom):
        resp = _post_results(client, seeded["job_id"], _results_payload())

    assert resp.status_code == 500
    assert resp.json()["error"]["code"] == "INTERNAL_ERROR"

    with session_factory() as db:
        assert db.execute(select(Incident)).scalars().all() == []
        assert db.execute(select(SafetyScore)).scalars().all() == []
        assert db.execute(select(RiskAssessment)).scalars().all() == []
        job = db.get(ProcessingJob, seeded["job_id"])
        assert job.status == "RUNNING"  # Unchanged — full rollback.
        assert job.completed_at is None


def test_invalid_payloads_return_422_envelope(test_env) -> None:
    client, session_factory = test_env
    seeded = _seed_job(session_factory)

    bad_payloads = [
        {**_results_payload(), "coverage_verified": "not-a-bool"},
        {**_results_payload(), "frames_processed": -1},
        _results_payload(
            incidents=[_incident_payload(confirmed_timestamp_sec=0.5,
                                          start_timestamp_sec=2.0)]
        ),
        _results_payload(incidents=[_incident_payload(confidence=1.5)]),
        _results_payload(incidents=[_incident_payload(severity="EXTREME")]),
        _results_payload(incidents=[_incident_payload(event_key="")]),
        _results_payload(score={**_insufficient_score(), "score": 50.0}),
        _results_payload(
            risks=[_risk_row(zone_id="ALL", level="LOW")],
            coverage_verified=False,
        ),
    ]
    for payload in bad_payloads:
        resp = _post_results(client, seeded["job_id"], payload)
        assert resp.status_code == 422, f"Expected 422, got {resp.status_code}: {resp.text}"
        assert resp.json()["error"]["code"] == "VALIDATION_ERROR"

    # Job must remain untouched after rejected submissions.
    with session_factory() as db:
        job = db.get(ProcessingJob, seeded["job_id"])
        assert job.status == "RUNNING"


def test_results_response_and_job_detail_use_utc_timestamps(test_env) -> None:
    client, session_factory = test_env
    seeded = _seed_job(session_factory)

    resp = _post_results(client, seeded["job_id"], _results_payload())
    assert resp.status_code == 200
    assert resp.json()["completed_at"].endswith("Z")

    detail = client.get(f"/api/v1/jobs/{seeded['job_id']}", headers=client.user_headers)  # type: ignore[attr-defined]
    assert detail.status_code == 200
    body = detail.json()
    assert body["status"] == "COMPLETED"
    assert body["result_summary"]["confirmed_incident_count"] == 1
    assert body["result_summary"]["safety_score"]["status"] == "INSUFFICIENT_COVERAGE"
    assert body["completed_at"].endswith("Z")
    assert body["updated_at"].endswith("Z")


# ---------------------------------------------------------------------------
# Job status reporting
# ---------------------------------------------------------------------------


def _post_status(client: TestClient, job_id, payload: dict):
    return client.post(
        f"/api/v1/jobs/{job_id}/status",
        json=payload,
        headers=AUTH_HEADERS,
    )


def test_status_update_progress_and_transitions(test_env) -> None:
    client, session_factory = test_env
    seeded = _seed_job(session_factory, status="QUEUED")

    resp = _post_status(
        client,
        seeded["job_id"],
        {"status": "RUNNING", "stage": "DETECTING", "progress_pct": 25.0,
         "frames_processed": 30},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "RUNNING"
    assert body["stage"] == "DETECTING"
    assert body["progress_pct"] == 25.0
    assert body["frames_processed"] == 30
    assert body["started_at"].endswith("Z")

    resp2 = _post_status(
        client,
        seeded["job_id"],
        {"progress_pct": 80.0, "frames_processed": 96},
    )
    assert resp2.status_code == 200
    assert resp2.json()["progress_pct"] == 80.0

    resp3 = _post_status(client, seeded["job_id"], {"status": "FAILED"})
    assert resp3.status_code == 200
    assert resp3.json()["status"] == "FAILED"
    assert resp3.json()["completed_at"].endswith("Z")


def test_status_update_rejects_completed_and_bad_transitions(test_env) -> None:
    client, session_factory = test_env
    seeded = _seed_job(session_factory, status="RUNNING")

    # COMPLETED cannot be set via the status endpoint.
    resp = _post_status(client, seeded["job_id"], {"status": "COMPLETED"})
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "JOB_INVALID_STATE"

    # RUNNING -> QUEUED is not allowed.
    resp = _post_status(client, seeded["job_id"], {"status": "QUEUED"})
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "JOB_INVALID_STATE"

    # Unknown status value -> 422 validation envelope.
    resp = _post_status(client, seeded["job_id"], {"status": "EXPLODED"})
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"

    # Out-of-range progress -> 422.
    for bad_progress in (-1, 101):
        resp = _post_status(client, seeded["job_id"], {"progress_pct": bad_progress})
        assert resp.status_code == 422

    # Empty update body -> 422.
    resp = _post_status(client, seeded["job_id"], {})
    assert resp.status_code == 422

    # Missing job -> 404.
    resp = _post_status(client, uuid4(), {"status": "RUNNING"})
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "JOB_NOT_FOUND"


def test_status_update_on_terminal_job_is_rejected_or_replayed(test_env) -> None:
    client, session_factory = test_env
    seeded = _seed_job(session_factory, status="COMPLETED")

    # Exact replay of terminal status is an idempotent no-op.
    resp = _post_status(client, seeded["job_id"], {"status": "COMPLETED"})
    # Note: COMPLETED via /status is always rejected, even as a replay.
    assert resp.status_code == 409

    resp = _post_status(client, seeded["job_id"], {"status": "RUNNING"})
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "JOB_INVALID_STATE"

    resp = _post_status(client, seeded["job_id"], {"progress_pct": 50.0})
    assert resp.status_code == 409


def test_status_then_results_full_flow(test_env) -> None:
    client, session_factory = test_env
    seeded = _seed_job(session_factory, status="QUEUED")

    client.post(
        f"/api/v1/jobs/{seeded['job_id']}/status",
        json={"status": "RUNNING", "stage": "SAFETY_ANALYSIS", "progress_pct": 90.0},
        headers=AUTH_HEADERS,
    )
    resp = _post_results(client, seeded["job_id"], _results_payload())
    assert resp.status_code == 200

    detail = client.get(
        f"/api/v1/jobs/{seeded['job_id']}",
        headers=client.user_headers,  # type: ignore[attr-defined]
    ).json()
    assert detail["status"] == "COMPLETED"
    assert detail["stage"] == "SAFETY_ANALYSIS"
    assert detail["progress_pct"] == 90.0
    assert detail["frames_processed"] == 120  # results payload value wins


# ---------------------------------------------------------------------------
# Audit-fix coverage: replay semantics, monotonic progress, conflicts
# ---------------------------------------------------------------------------


def test_divergent_payload_on_completed_job_is_still_a_replay(test_env) -> None:
    """[PROVISIONAL] Replay cannot verify payload equivalence (no fingerprint
    stored — project has no migration strategy). A different valid payload is
    accepted as a replay with no writes."""
    client, session_factory = test_env
    seeded = _seed_job(session_factory)

    first = _post_results(client, seeded["job_id"], _results_payload())
    assert first.status_code == 200

    divergent = _results_payload(
        incidents=[
            _incident_payload(
                incident_id="INC-DIFFERENT1",
                event_key="VID_X|UNSAFE_PROXIMITY|5|ZONE_CRANE_01|start=9.000",
                event_type="UNSAFE_PROXIMITY",
            )
        ],
        frames_processed=999,
        model_name="other-model",
    )
    second = _post_results(client, seeded["job_id"], divergent)
    assert second.status_code == 200
    body = second.json()
    assert body["replayed"] is True
    assert body["incidents_created"] == 0
    # The divergent incident's event_key does not exist -> not counted as dup.
    assert body["incidents_skipped_duplicates"] == 0

    with session_factory() as db:
        incidents = db.execute(select(Incident)).scalars().all()
        assert len(incidents) == 1  # Original row only; divergent payload ignored.
        job = db.get(ProcessingJob, seeded["job_id"])
        assert job.model_name == "yolo-test"  # Not overwritten by replay.
        assert job.frames_processed == 120


def test_invalid_coverage_payload_rejected_even_on_completed_job(test_env) -> None:
    """Validation (incl. coverage rules) runs before the replay path."""
    client, session_factory = test_env
    seeded = _seed_job(session_factory)

    assert _post_results(client, seeded["job_id"], _results_payload()).status_code == 200

    bad = _results_payload(
        score=_calculated_score(),
        coverage_verified=False,
        incidents=[],
        risks=[],
    )
    resp = _post_results(client, seeded["job_id"], bad)
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"


def test_duplicate_event_keys_within_single_payload(test_env) -> None:
    client, session_factory = test_env
    seeded = _seed_job(session_factory)

    dup_incident = _incident_payload(
        incident_id="INC-DUP000000001",
        event_key="VID_X|RESTRICTED_ZONE_INTRUSION|17|ZONE_CRANE_01|start=1.000",
    )
    other = _incident_payload(
        incident_id="INC-OTHER000002",
        event_key="VID_X:NO_VEST:3|start=7.000",
        event_type="NO_VEST",
        track_id=3,
        zone_id=None,
        severity="MEDIUM",
    )
    resp = _post_results(
        client,
        seeded["job_id"],
        _results_payload(incidents=[dup_incident, dup_incident, other]),
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["incidents_created"] == 2
    assert body["incidents_skipped_duplicates"] == 1

    with session_factory() as db:
        rows = db.execute(select(Incident)).scalars().all()
        assert len(rows) == 2


def test_cancelled_job_rejects_results_and_status_mutations(test_env) -> None:
    client, session_factory = test_env
    seeded = _seed_job(session_factory, status="CANCELLED")

    resp = _post_results(client, seeded["job_id"], _results_payload())
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "JOB_INVALID_STATE"

    resp = _post_status(client, seeded["job_id"], {"progress_pct": 10.0})
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "JOB_INVALID_STATE"


def test_failed_job_status_mutation_rejected(test_env) -> None:
    client, session_factory = test_env
    seeded = _seed_job(session_factory, status="FAILED")

    resp = _post_status(client, seeded["job_id"], {"status": "RUNNING"})
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "JOB_INVALID_STATE"

    # Exact terminal replay is still an idempotent no-op.
    resp = _post_status(client, seeded["job_id"], {"status": "FAILED"})
    assert resp.status_code == 200
    assert resp.json()["status"] == "FAILED"


def test_zone_scoped_safety_score_resolves_zone_pk(test_env) -> None:
    client, session_factory = test_env
    seeded = _seed_job(session_factory)

    zone_score = {
        **_calculated_score(),
        "assessment_scope": "zone",
        "scope_id": "ZONE_CRANE_01",
    }
    resp = _post_results(
        client,
        seeded["job_id"],
        _results_payload(
            coverage_verified=True,
            score=zone_score,
            risks=[_risk_row(zone_id="ZONE_CRANE_01")],
        ),
    )
    assert resp.status_code == 200, resp.text

    with session_factory() as db:
        score = db.execute(select(SafetyScore)).scalar_one()
        assert score.assessment_scope == "zone"
        assert score.scope_id == "ZONE_CRANE_01"
        assert score.zone_pk == seeded["zone_id"]


def test_queued_job_results_submission_sets_started_and_completed(test_env) -> None:
    client, session_factory = test_env
    seeded = _seed_job(session_factory, status="QUEUED")

    resp = _post_results(client, seeded["job_id"], _results_payload())
    assert resp.status_code == 200

    with session_factory() as db:
        job = db.get(ProcessingJob, seeded["job_id"])
        assert job.status == "COMPLETED"
        assert job.started_at is not None
        assert job.completed_at is not None


def test_progress_and_frames_regression_rejected(test_env) -> None:
    client, session_factory = test_env
    seeded = _seed_job(session_factory, status="RUNNING")

    setup = _post_status(
        client,
        seeded["job_id"],
        {"progress_pct": 80.0, "frames_processed": 96, "stage": "DETECTING"},
    )
    assert setup.status_code == 200

    for payload in (
        {"progress_pct": 79.9},
        {"progress_pct": 10.0},
        {"frames_processed": 95},
        {"frames_processed": 0},
    ):
        resp = _post_status(client, seeded["job_id"], payload)
        assert resp.status_code == 409, f"{payload} -> {resp.status_code}"
        assert resp.json()["error"]["code"] == "JOB_INVALID_STATE"

    # Equal values are allowed (idempotent heartbeat).
    resp = _post_status(
        client, seeded["job_id"], {"progress_pct": 80.0, "frames_processed": 96}
    )
    assert resp.status_code == 200

    # Monotonic increase still works.
    resp = _post_status(
        client, seeded["job_id"], {"progress_pct": 90.0, "frames_processed": 100}
    )
    assert resp.status_code == 200
    assert resp.json()["progress_pct"] == 90.0


def test_worker_endpoints_reject_missing_and_invalid_tokens(test_env) -> None:
    client, session_factory = test_env
    seeded = _seed_job(session_factory, status="QUEUED")

    for url, body in (
        (f"/api/v1/jobs/{seeded['job_id']}/status", {"status": "RUNNING"}),
        (f"/api/v1/jobs/{seeded['job_id']}/results", _results_payload()),
    ):
        missing = client.post(url, json=body)
        assert missing.status_code == 401
        assert missing.json()["error"]["code"] == "UNAUTHORIZED"

        wrong = client.post(url, json=body, headers={"X-Worker-Token": "wrong-token"})
        assert wrong.status_code == 401
        assert wrong.json()["error"]["code"] == "UNAUTHORIZED"

    # Bearer token format is also accepted.
    bearer_ok = client.post(
        f"/api/v1/jobs/{seeded['job_id']}/status",
        json={"status": "RUNNING"},
        headers={"Authorization": f"Bearer {TEST_WORKER_TOKEN}"},
    )
    assert bearer_ok.status_code == 200


def test_worker_endpoints_fail_closed_when_token_unconfigured(tmp_path: Path) -> None:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    seeded = _seed_job(TestingSessionLocal, status="QUEUED")

    def _override_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    unconfigured = Settings(
        video_upload_dir=tmp_path / "uploads",
        database_url="sqlite:///:memory:",
        worker_api_token=None,
    )
    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = lambda: unconfigured
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            resp = client.post(
                f"/api/v1/jobs/{seeded['job_id']}/status",
                json={"status": "RUNNING"},
                headers={"X-Worker-Token": "anything"},
            )
            assert resp.status_code == 503
            assert resp.json()["error"]["code"] == "WORKER_AUTH_NOT_CONFIGURED"
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_integrity_error_maps_to_409_without_db_details(test_env) -> None:
    """A unique-constraint conflict (e.g. cross-job race on event_key) returns
    409 DUPLICATE_RESULT, not a 500 leaking DB internals."""
    from sqlalchemy.exc import IntegrityError

    client, session_factory = test_env
    seeded = _seed_job(session_factory)

    def _raise_integrity(self, session=None):
        raise IntegrityError("INSERT", {}, Exception("UNIQUE constraint failed"))

    with patch.object(Session, "commit", _raise_integrity):
        resp = _post_results(client, seeded["job_id"], _results_payload())

    assert resp.status_code == 409
    body = resp.json()
    assert body["error"]["code"] == "DUPLICATE_RESULT"
    assert "UNIQUE" not in resp.text
    assert "constraint" not in resp.text.lower() or "duplicate" in body["error"]["message"].lower()

    with session_factory() as db:
        assert db.execute(select(Incident)).scalars().all() == []
        assert db.get(ProcessingJob, seeded["job_id"]).status == "RUNNING"
