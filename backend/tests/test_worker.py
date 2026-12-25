"""Tests for backend/app/worker.py (automated single-process video worker)."""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

import pytest
from app.core.config import Settings
from app.db.base import Base, utc_now
from app.db.models import (
    Detection,
    Incident,
    ProcessingJob,
    RiskAssessment,
    SafetyScore,
    Video,
    Zone,
)
from app.worker import (
    _load_active_ai_zones,
    claim_next_queued_job,
    process_claimed_job,
    recover_stale_jobs,
    run_once,
)
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool


@pytest.fixture()
def worker_env(tmp_path: Path):
    upload_dir = tmp_path / "uploads"
    output_dir = tmp_path / "outputs"
    weights = tmp_path / "best.pt"
    upload_dir.mkdir(parents=True)
    output_dir.mkdir(parents=True)
    weights.write_bytes(b"fake-weights")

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
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    settings = Settings(
        video_upload_dir=upload_dir,
        worker_output_dir=output_dir,
        ai_model_weights=weights,
        database_url="sqlite:///:memory:",
    )
    try:
        yield session_factory, settings, upload_dir
    finally:
        engine.dispose()


def _seed_queued_video(
    session_factory,
    upload_dir: Path,
    *,
    storage_name: str = "sample.mp4",
    create_file: bool = True,
):
    if create_file:
        (upload_dir / storage_name).write_bytes(b"\x00\x00\x00\x18ftypmp42")
    with session_factory() as db:
        video = Video(
            source_filename="site.mp4",
            storage_path=storage_name,
            content_type="video/mp4",
            file_size_bytes=100,
        )
        job = ProcessingJob(video=video, status="QUEUED")
        active_zone = Zone(
            zone_id="ZONE_ACTIVE",
            name="Active Crane Zone",
            zone_type="restricted",
            criticality="HIGH",
            polygon=[[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]],
            is_active=True,
        )
        inactive_zone = Zone(
            zone_id="ZONE_INACTIVE",
            name="Old Zone",
            zone_type="restricted",
            criticality="LOW",
            polygon=[[0.0, 0.0], [0.5, 0.0], [0.5, 0.5]],
            is_active=False,
        )
        db.add_all([video, job, active_zone, inactive_zone])
        db.commit()
        return video.id, job.id


def _write_fake_detections(output_dir: Path, video_id: str) -> dict[str, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": "1.0",
        "video_id": video_id,
        "video_metadata": {
            "source_fps": 10.0,
            "width": 1280,
            "height": 720,
            "duration_sec": 3.0,
            "decoded_frames": 30,
            "frame_stride": 10,
            "sampled_frames": 3,
            "timestamp_basis": "frame_index/source_fps",
        },
        "model": {"name": "best", "version": "best.pt"},
        "frames": [
            {
                "frame_index": 0,
                "timestamp_sec": 0.0,
                "detections": [
                    {
                        "class_id": 0,
                        "class_name": "person",
                        "bbox_xyxy": [100.0, 100.0, 200.0, 300.0],
                        "confidence": 0.92,
                        "track_id": 1,
                    }
                ],
            },
            {
                "frame_index": 10,
                "timestamp_sec": 1.0,
                "detections": [
                    {
                        "class_id": 0,
                        "class_name": "person",
                        "bbox_xyxy": [105.0, 100.0, 205.0, 300.0],
                        "confidence": 0.91,
                        "track_id": 1,
                    }
                ],
            },
            {
                "frame_index": 20,
                "timestamp_sec": 2.0,
                "detections": [
                    {
                        "class_id": 0,
                        "class_name": "person",
                        "bbox_xyxy": [110.0, 100.0, 210.0, 300.0],
                        "confidence": 0.90,
                        "track_id": 1,
                    }
                ],
            },
        ],
    }
    detections_path = output_dir / "detections.json"
    detections_path.write_text(json.dumps(payload), encoding="utf-8")
    return {"detections.json": detections_path}


def test_claim_prevents_duplicate_processing(worker_env) -> None:
    session_factory, _settings, upload_dir = worker_env
    _video_id, job_id = _seed_queued_video(session_factory, upload_dir)

    first = claim_next_queued_job(session_factory)
    second = claim_next_queued_job(session_factory)

    assert first == job_id
    assert second is None

    with session_factory() as db:
        job = db.get(ProcessingJob, job_id)
        assert job.status == "RUNNING"
        assert job.started_at is not None


def test_run_once_processes_video_persists_results_and_preserves_insufficient_coverage(
    worker_env,
) -> None:
    session_factory, settings, upload_dir = worker_env
    video_id, job_id = _seed_queued_video(session_factory, upload_dir)

    def fake_runner(_video_path: Path, out_dir: Path, config: dict):
        return _write_fake_detections(out_dir, config["video_id"])

    claimed = run_once(
        session_factory=session_factory,
        app_settings=settings,
        pipeline_runner=fake_runner,
    )
    assert claimed is True

    with session_factory() as db:
        job = db.get(ProcessingJob, job_id)
        video = db.get(Video, video_id)
        assert job.status == "COMPLETED"
        assert job.frames_processed == 3
        assert job.coverage_verified is False
        assert job.completed_at is not None
        assert job.model_name == "best"
        assert job.analysis_metadata is not None
        assert isinstance(job.analysis_metadata, dict)
        assert job.analysis_metadata["tracking_available"] is True
        assert job.analysis_metadata["behavior_analysis_status"] == "NOT_AVAILABLE"
        assert isinstance(job.analysis_metadata["ppe_observation_summary"], dict)
        assert isinstance(job.analysis_metadata["limitations"], list)
        assert video.frame_width == 1280
        assert video.frame_height == 720
        assert video.fps == 10.0

        detections = db.execute(select(Detection)).scalars().all()
        assert len(detections) == 3

        score = db.execute(select(SafetyScore)).scalar_one()
        assert score.status == "INSUFFICIENT_COVERAGE"
        assert score.score is None
        assert score.coverage_verified is False

        risks = db.execute(select(RiskAssessment)).scalars().all()
        assert len(risks) >= 1
        assert all(r.risk_level == "INSUFFICIENT_DATA" for r in risks)


def test_missing_video_file_marks_job_failed(worker_env) -> None:
    session_factory, settings, upload_dir = worker_env
    _video_id, job_id = _seed_queued_video(
        session_factory,
        upload_dir,
        storage_name="missing.mp4",
        create_file=False,
    )

    claimed = claim_next_queued_job(session_factory)
    assert claimed == job_id
    ok = process_claimed_job(
        job_id,
        session_factory=session_factory,
        app_settings=settings,
    )
    assert ok is False

    with session_factory() as db:
        job = db.get(ProcessingJob, job_id)
        assert job.status == "FAILED"
        assert job.error_code == "VIDEO_FILE_MISSING"
        assert job.completed_at is not None


def test_path_traversal_storage_path_rejected(worker_env) -> None:
    session_factory, settings, upload_dir = worker_env
    _video_id, job_id = _seed_queued_video(
        session_factory,
        upload_dir,
        storage_name="../outside.mp4",
        create_file=False,
    )

    claim_next_queued_job(session_factory)
    ok = process_claimed_job(
        job_id,
        session_factory=session_factory,
        app_settings=settings,
    )
    assert ok is False

    with session_factory() as db:
        job = db.get(ProcessingJob, job_id)
        assert job.status == "FAILED"
        assert job.error_code == "INVALID_VIDEO_PATH"


def test_pipeline_failure_marks_job_failed_with_no_partial_rows(worker_env) -> None:
    session_factory, settings, upload_dir = worker_env
    _video_id, job_id = _seed_queued_video(session_factory, upload_dir)

    def boom_runner(_video_path: Path, _out_dir: Path, _config: dict):
        raise RuntimeError("YOLO inference exploded")

    with patch("app.worker.logger"):
        run_once(
            session_factory=session_factory,
            app_settings=settings,
            pipeline_runner=boom_runner,
        )

    with session_factory() as db:
        job = db.get(ProcessingJob, job_id)
        assert job.status == "FAILED"
        assert job.error_code == "PIPELINE_FAILED"
        assert "YOLO inference exploded" in (job.error_message or "")
        assert db.execute(select(Detection)).scalars().all() == []
        assert db.execute(select(Incident)).scalars().all() == []
        assert db.execute(select(SafetyScore)).scalars().all() == []


def _mark_running_with_heartbeat_age(
    session_factory, job_id, *, age: timedelta
) -> None:
    """Force a job into RUNNING with a controlled ``updated_at`` age."""
    with session_factory() as db:
        job = db.get(ProcessingJob, job_id)
        job.status = "RUNNING"
        job.started_at = utc_now() - age
        job.updated_at = utc_now() - age
        db.commit()


def test_stale_running_job_is_recovered_and_reprocessed(worker_env) -> None:
    session_factory, settings, upload_dir = worker_env
    _video_id, job_id = _seed_queued_video(session_factory, upload_dir)
    _mark_running_with_heartbeat_age(
        session_factory, job_id, age=timedelta(hours=2)
    )

    recovered = recover_stale_jobs(session_factory, timeout_sec=1800.0)
    assert recovered == 1

    with session_factory() as db:
        job = db.get(ProcessingJob, job_id)
        assert job.status == "QUEUED"
        assert job.stage == "QUEUED"
        assert job.progress_pct == 0.0
        assert job.frames_processed == 0
        assert job.started_at is None

    # The re-queued job can be claimed and processed normally.
    def fake_runner(_video_path: Path, out_dir: Path, config: dict):
        return _write_fake_detections(out_dir, config["video_id"])

    assert run_once(
        session_factory=session_factory,
        app_settings=settings,
        pipeline_runner=fake_runner,
    ) is True
    with session_factory() as db:
        assert db.get(ProcessingJob, job_id).status == "COMPLETED"


def test_recently_active_running_job_is_not_recovered(worker_env) -> None:
    session_factory, _settings, upload_dir = worker_env
    _video_id, job_id = _seed_queued_video(session_factory, upload_dir)
    claim_next_queued_job(session_factory)  # RUNNING with fresh updated_at

    assert recover_stale_jobs(session_factory, timeout_sec=1800.0) == 0
    with session_factory() as db:
        assert db.get(ProcessingJob, job_id).status == "RUNNING"


def test_concurrent_recovery_attempts_recover_only_once(worker_env) -> None:
    """A second recovery pass (e.g. another worker) finds nothing to do."""
    session_factory, _settings, upload_dir = worker_env
    _video_id, job_id = _seed_queued_video(session_factory, upload_dir)
    _mark_running_with_heartbeat_age(
        session_factory, job_id, age=timedelta(hours=2)
    )

    assert recover_stale_jobs(session_factory, timeout_sec=1800.0) == 1
    # Job is now QUEUED — a racing recovery cannot touch it, and even if it
    # were re-claimed its fresh heartbeat keeps it safe.
    assert recover_stale_jobs(session_factory, timeout_sec=1800.0) == 0

    claim_next_queued_job(session_factory)  # re-claimed -> RUNNING, fresh heartbeat
    assert recover_stale_jobs(session_factory, timeout_sec=1800.0) == 0
    with session_factory() as db:
        assert db.get(ProcessingJob, job_id).status == "RUNNING"


def test_recovery_after_worker_crash_leaves_no_duplicates(worker_env) -> None:
    """Simulate a crash mid-run: stale RUNNING job recovered via run_once,
    then reprocessed — incidents/scores must not duplicate."""
    session_factory, settings, upload_dir = worker_env
    video_id, job_id = _seed_queued_video(session_factory, upload_dir)
    _mark_running_with_heartbeat_age(
        session_factory, job_id, age=timedelta(hours=3)
    )

    def fake_runner(_video_path: Path, out_dir: Path, config: dict):
        return _write_fake_detections(out_dir, config["video_id"])

    # run_once recovers the stale job, claims it, and processes it.
    assert run_once(
        session_factory=session_factory,
        app_settings=settings,
        pipeline_runner=fake_runner,
    ) is True

    with session_factory() as db:
        job = db.get(ProcessingJob, job_id)
        assert job.status == "COMPLETED"
        assert len(db.execute(select(Incident).where(Incident.video_id == video_id)).scalars().all()) == 1
        assert len(db.execute(select(Detection).where(Detection.video_id == video_id)).scalars().all()) == 3
        assert len(db.execute(select(SafetyScore).where(SafetyScore.job_id == job_id)).scalars().all()) == 1


def test_recover_does_not_touch_terminal_or_queued_jobs(worker_env) -> None:
    session_factory, _settings, upload_dir = worker_env
    _video_id, job_id = _seed_queued_video(session_factory, upload_dir)
    # QUEUED job with artificially old timestamp must NOT be recovered.
    with session_factory() as db:
        job = db.get(ProcessingJob, job_id)
        job.updated_at = utc_now() - timedelta(days=1)
        db.commit()

    assert recover_stale_jobs(session_factory, timeout_sec=60.0) == 0
    with session_factory() as db:
        assert db.get(ProcessingJob, job_id).status == "QUEUED"


def test_load_active_ai_zones_excludes_inactive(worker_env) -> None:
    """The worker must only feed is_active zones to safety intelligence."""
    session_factory, _settings, _upload_dir = worker_env
    polygon = [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0]]
    with session_factory() as db:
        db.add_all(
            [
                Zone(
                    zone_id="ZONE_LIVE",
                    name="Live Zone",
                    zone_type="restricted",
                    criticality="HIGH",
                    polygon=polygon,
                    is_active=True,
                ),
                Zone(
                    zone_id="ZONE_OFF",
                    name="Deactivated Zone",
                    zone_type="restricted",
                    criticality="LOW",
                    polygon=polygon,
                    is_active=False,
                ),
            ]
        )
        db.commit()

    with session_factory() as db:
        zones = _load_active_ai_zones(db)

    assert [z.zone_id for z in zones] == ["ZONE_LIVE"]
