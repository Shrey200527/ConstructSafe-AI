"""Tests for the shared result-persistence service used by worker + API."""

from __future__ import annotations

from pathlib import Path

import pytest
from app.db.base import Base
from app.db.models import Incident, ProcessingJob, RiskAssessment, SafetyScore, Video
from app.services.job_result_persistence import persist_finalized_results
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool


@pytest.fixture()
def persist_env(tmp_path: Path):
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    try:
        yield session_factory
    finally:
        engine.dispose()


def _seed_running_job(session_factory):
    with session_factory() as db:
        video = Video(
            source_filename="site.mp4",
            storage_path="site.mp4",
            content_type="video/mp4",
            file_size_bytes=10,
        )
        job = ProcessingJob(video=video, status="RUNNING")
        db.add_all([video, job])
        db.commit()
        return video.id, job.id


def _incident(event_key: str, zone_id: str | None = "Z1") -> dict:
    return {
        "incident_id": f"INC-{event_key}",
        "event_key": event_key,
        "video_id": "ignored",
        "event_type": "MISSING_HARNESS",
        "track_id": 4,
        "zone_id": zone_id,
        "start_timestamp_sec": 1.0,
        "confirmed_timestamp_sec": 1.5,
        "duration_sec": 2.0,
        "severity": "HIGH",
        "confidence": 0.9,
        "evidence_frame_index": 15,
        "explanation": "test incident",
        "factors": {},
        "status": "OPEN",
    }


def _score() -> dict:
    return {
        "score": None,
        "status": "INSUFFICIENT_COVERAGE",
        "assessment_scope": "video",
        "scope_id": None,
        "incident_count": 1,
        "component_penalties": {},
        "score_version": "v1",
        "explanation": "unverified",
    }


def test_duplicate_event_keys_within_payload_are_skipped(persist_env) -> None:
    session_factory = persist_env
    _video_id, job_id = _seed_running_job(session_factory)

    with session_factory() as db:
        job = db.get(ProcessingJob, job_id)
        result = persist_finalized_results(
            db,
            job=job,
            incidents=[_incident("k1"), _incident("k1")],
            safety_score=_score(),
            risk_assessments=[],
            coverage_verified=False,
        )
        db.commit()

    assert result.incidents_created == 1
    assert result.incidents_skipped_duplicates == 1
    with session_factory() as db:
        assert len(db.execute(select(Incident)).scalars().all()) == 1


def test_second_persist_skips_existing_event_keys(persist_env) -> None:
    session_factory = persist_env
    _video_id, job_id = _seed_running_job(session_factory)

    for _ in range(2):
        with session_factory() as db:
            job = db.get(ProcessingJob, job_id)
            result = persist_finalized_results(
                db,
                job=job,
                incidents=[_incident("k1")],
                safety_score=_score(),
                risk_assessments=[],
                coverage_verified=False,
            )
            db.commit()

    assert result.incidents_created == 0
    assert result.incidents_skipped_duplicates == 1
    with session_factory() as db:
        assert len(db.execute(select(Incident)).scalars().all()) == 1
        # Score rows are per-attempt snapshots; replay protection lives in
        # the callers (API replay path / single-attempt worker claim).
        assert len(db.execute(select(SafetyScore)).scalars().all()) == 2


def test_empty_incidents_persist_score_and_complete_job(persist_env) -> None:
    session_factory = persist_env
    _video_id, job_id = _seed_running_job(session_factory)

    with session_factory() as db:
        job = db.get(ProcessingJob, job_id)
        result = persist_finalized_results(
            db,
            job=job,
            incidents=[],
            safety_score=_score(),
            risk_assessments=[
                {
                    "zone_id": "ALL",
                    "risk_level": "INSUFFICIENT_DATA",
                    "risk_score": None,
                    "incident_count": 0,
                    "severity_weighted_count": None,
                    "contributors": [],
                    "method": "RULE_BASED_RECURRENT_RISK",
                }
            ],
            coverage_verified=False,
            frames_processed=10,
            stage="COMPLETED",
            progress_pct=100.0,
        )
        db.commit()

    assert result.incidents_created == 0
    with session_factory() as db:
        job = db.get(ProcessingJob, job_id)
        assert job.status == "COMPLETED"
        assert job.stage == "COMPLETED"
        assert job.progress_pct == 100.0
        assert job.frames_processed == 10
        assert job.coverage_verified is False
        assert db.execute(select(Incident)).scalars().all() == []
        score = db.execute(select(SafetyScore)).scalar_one()
        assert score.status == "INSUFFICIENT_COVERAGE"
        risk = db.execute(select(RiskAssessment)).scalar_one()
        assert risk.zone_ref == "ALL"
        assert risk.zone_pk is None  # sentinel preserved, no fake zone row
