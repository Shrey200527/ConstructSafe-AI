"""Offline tests for SQLAlchemy database foundation and ORM models.

All tests run without a PostgreSQL server using metadata/DDL compilation for
PostgreSQL and an in-memory SQLite database for relationship and constraint checks.
"""

from __future__ import annotations

import pytest
from app.core.config import Settings
from app.db import session as db_session
from app.db.base import Base
from app.db.config import build_engine_kwargs, is_sqlite_url
from app.db.models import (
    Detection,
    Incident,
    ProcessingJob,
    RiskAssessment,
    SafetyScore,
    Video,
    Zone,
)
from app.main import app, health_check, root
from sqlalchemy import UniqueConstraint, create_engine, event
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateTable

EXPECTED_TABLES = {
    "videos",
    "processing_jobs",
    "detections",
    "zones",
    "incidents",
    "safety_scores",
    "risk_assessments",
    "users",
    "reports",
}


@pytest.fixture()
def sqlite_session() -> Session:
    """Create a fresh in-memory SQLite database with foreign keys enabled."""
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _enable_sqlite_fks(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()


def test_all_expected_tables_registered() -> None:
    assert set(Base.metadata.tables.keys()) == EXPECTED_TABLES


def test_postgresql_ddl_compiles_with_native_types() -> None:
    dialect = postgresql.dialect()
    compiled = {
        name: str(CreateTable(table).compile(dialect=dialect))
        for name, table in Base.metadata.tables.items()
    }

    assert "UUID" in compiled["videos"]
    assert "DOUBLE PRECISION" in compiled["videos"]
    assert "TIMESTAMP WITH TIME ZONE" in compiled["videos"]
    assert "BIGSERIAL" in compiled["detections"]
    assert "JSONB" in compiled["zones"]
    assert "JSONB" in compiled["incidents"]
    assert "JSONB" in compiled["safety_scores"]
    assert "JSONB" in compiled["risk_assessments"]
    assert "uq_incidents_video_event_key" in compiled["incidents"]
    assert "ck_safety_scores_score_matches_status" in compiled["safety_scores"]
    assert "ck_safety_scores_calculated_requires_coverage" in compiled["safety_scores"]
    assert "ck_risk_assessments_risk_score_matches_level" in compiled["risk_assessments"]
    assert "ck_risk_assessments_assessed_risk_requires_coverage" in compiled["risk_assessments"]


def test_incident_unique_constraint_exists_on_video_and_event_key() -> None:
    table = Base.metadata.tables["incidents"]
    unique_col_sets = [
        {col.name for col in constraint.columns}
        for constraint in table.constraints
        if isinstance(constraint, UniqueConstraint)
    ]
    assert {"video_id", "event_key"} in unique_col_sets


def test_session_module_is_lazy_and_app_starts_without_postgres() -> None:
    db_session.dispose_engine()
    assert db_session._engine is None
    assert db_session._session_factory is None
    assert root()["status"] == "running"
    assert health_check() == {"status": "healthy", "project": "ConstructSafe AI"}
    assert "/" in app.openapi()["paths"]


def test_database_config_helpers() -> None:
    sqlite_settings = Settings(database_url="sqlite:///:memory:", db_echo=True)
    pg_settings = Settings(
        database_url="postgresql+psycopg://user:pass@localhost:5432/testdb",
        db_echo=False,
    )

    assert is_sqlite_url(sqlite_settings.database_url) is True
    assert build_engine_kwargs(sqlite_settings)["connect_args"] == {"check_same_thread": False}
    assert build_engine_kwargs(sqlite_settings)["echo"] is True

    assert is_sqlite_url(pg_settings.database_url) is False
    assert "connect_args" not in build_engine_kwargs(pg_settings)
    assert build_engine_kwargs(pg_settings)["pool_pre_ping"] is True


def test_models_round_trip_and_relationships(sqlite_session: Session) -> None:
    video = Video(
        source_filename="testing_video_1.mp4",
        storage_path="uploads/testing_video_1.mp4",
        content_type="video/mp4",
        file_size_bytes=18_432_910,
        frame_width=480,
        frame_height=854,
        fps=30.0,
        frame_count=1275,
        duration_sec=42.5,
    )
    job = ProcessingJob(video=video, status="QUEUED", coverage_verified=False)
    zone = Zone(
        zone_id="ZONE_CRANE_01",
        name="Crane Perimeter",
        zone_type="RESTRICTED",
        criticality="HIGH",
        polygon=[[0.2, 0.2], [0.8, 0.2], [0.8, 0.8], [0.2, 0.8]],
    )
    detection = Detection(
        video=video,
        job=job,
        frame_index=0,
        timestamp_sec=0.0,
        class_raw="helmet",
        class_normalized="helmet",
        bbox_x1=10.67,
        bbox_y1=308.7,
        bbox_x2=85.66,
        bbox_y2=373.85,
        confidence=0.8941,
        track_id=None,
    )
    incident = Incident(
        source_incident_id="INC-A1B2C3D4E5F6",
        video=video,
        job=job,
        zone=zone,
        zone_id=zone.zone_id,
        event_key="VID_001|RESTRICTED_ZONE_INTRUSION|17|ZONE_CRANE_01|start=2.533",
        event_type="RESTRICTED_ZONE_INTRUSION",
        track_id="17",
        start_timestamp_sec=2.533,
        confirmed_timestamp_sec=3.733,
        duration_sec=1.2,
        severity="HIGH",
        confidence=0.9017,
        evidence_frame_index=112,
        explanation="RESTRICTED_ZONE_INTRUSION confirmed after 4 observations over 1.20s.",
        factors={"observation_count": 4},
        status="OPEN",
    )
    score = SafetyScore(
        video=video,
        job=job,
        assessment_scope="video",
        scope_id="VID_001",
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
        explanation="A score is withheld until adequate video/assessment coverage is confirmed.",
    )
    risk = RiskAssessment(
        video=video,
        job=job,
        zone_pk=None,
        zone_ref="ALL",
        risk_level="INSUFFICIENT_DATA",
        risk_score=None,
        incident_count=0,
        severity_weighted_count=None,
        contributors=["Assessment coverage has not been verified."],
        coverage_verified=False,
    )

    sqlite_session.add_all([video, job, zone, detection, incident, score, risk])
    sqlite_session.commit()

    assert video.id is not None
    assert job.id is not None
    assert zone.id is not None
    assert detection.id is not None
    assert incident.id is not None
    assert incident.confirmation_status == "CONFIRMED"
    assert incident.status == "OPEN"
    assert score.score is None
    assert risk.zone_ref == "ALL"
    assert risk.zone_pk is None
    assert video.incidents == [incident]
    assert zone.incidents == [incident]


def test_incident_duplicate_event_key_rejected_per_video(sqlite_session: Session) -> None:
    video_1 = Video(
        source_filename="a.mp4",
        storage_path="uploads/a.mp4",
        content_type="video/mp4",
        file_size_bytes=1024,
    )
    video_2 = Video(
        source_filename="b.mp4",
        storage_path="uploads/b.mp4",
        content_type="video/mp4",
        file_size_bytes=2048,
    )
    sqlite_session.add_all([video_1, video_2])
    sqlite_session.flush()

    shared_key = "RESTRICTED_ZONE_INTRUSION|17|ZONE_CRANE_01|start=1.000"
    inc_1 = Incident(
        video=video_1,
        event_key=shared_key,
        event_type="RESTRICTED_ZONE_INTRUSION",
        start_timestamp_sec=1.0,
        confirmed_timestamp_sec=2.0,
        duration_sec=1.0,
        severity="HIGH",
        confidence=0.9,
        explanation="first",
    )
    inc_other_video = Incident(
        video=video_2,
        event_key=shared_key,
        event_type="RESTRICTED_ZONE_INTRUSION",
        start_timestamp_sec=1.0,
        confirmed_timestamp_sec=2.0,
        duration_sec=1.0,
        severity="HIGH",
        confidence=0.9,
        explanation="different video allowed",
    )
    sqlite_session.add_all([inc_1, inc_other_video])
    sqlite_session.commit()

    duplicate = Incident(
        video=video_1,
        event_key=shared_key,
        event_type="RESTRICTED_ZONE_INTRUSION",
        start_timestamp_sec=1.0,
        confirmed_timestamp_sec=2.0,
        duration_sec=1.0,
        severity="HIGH",
        confidence=0.9,
        explanation="duplicate on same video",
    )
    sqlite_session.add(duplicate)
    with pytest.raises(IntegrityError):
        sqlite_session.commit()
    sqlite_session.rollback()


def test_incident_check_constraints_enforced(sqlite_session: Session) -> None:
    video = Video(
        source_filename="c.mp4",
        storage_path="uploads/c.mp4",
        content_type="video/mp4",
        file_size_bytes=1024,
    )
    sqlite_session.add(video)
    sqlite_session.flush()

    invalid_severity = Incident(
        video=video,
        event_key="k1",
        event_type="NO_HELMET",
        start_timestamp_sec=0.0,
        confirmed_timestamp_sec=1.0,
        duration_sec=1.0,
        severity="EXTREME",
        confidence=0.8,
        explanation="bad severity",
    )
    sqlite_session.add(invalid_severity)
    with pytest.raises(IntegrityError):
        sqlite_session.commit()
    sqlite_session.rollback()


def test_video_cascade_deletes_dependent_rows(sqlite_session: Session) -> None:
    video = Video(
        source_filename="d.mp4",
        storage_path="uploads/d.mp4",
        content_type="video/mp4",
        file_size_bytes=4096,
    )
    job = ProcessingJob(video=video)
    incident = Incident(
        video=video,
        job=job,
        event_key="k-cascade",
        event_type="NO_HELMET",
        start_timestamp_sec=0.0,
        confirmed_timestamp_sec=1.5,
        duration_sec=1.5,
        severity="MEDIUM",
        confidence=0.75,
        explanation="cascade test",
    )
    sqlite_session.add_all([video, job, incident])
    sqlite_session.commit()

    sqlite_session.delete(video)
    sqlite_session.commit()

    assert sqlite_session.query(ProcessingJob).count() == 0
    assert sqlite_session.query(Incident).count() == 0


def test_safety_score_enforces_coverage_and_null_invariants(sqlite_session: Session) -> None:
    video = Video(
        source_filename="score.mp4",
        storage_path="uploads/score.mp4",
        content_type="video/mp4",
        file_size_bytes=1024,
    )
    sqlite_session.add(video)
    sqlite_session.commit()

    base_penalties = {
        "ppe_penalty": 0.0,
        "zone_penalty": 0.0,
        "proximity_penalty": 0.0,
        "behavior_penalty": 0.0,
        "recurrence_penalty": 0.0,
    }

    # INSUFFICIENT_COVERAGE must not silently store 0.0.
    zero_when_unverified = SafetyScore(
        video=video,
        assessment_scope="video",
        score=0.0,
        status="INSUFFICIENT_COVERAGE",
        coverage_verified=False,
        incident_count=0,
        component_penalties=base_penalties,
        score_version="0.1-provisional",
        explanation="invalid numeric score without coverage",
    )
    sqlite_session.add(zero_when_unverified)
    with pytest.raises(IntegrityError):
        sqlite_session.commit()
    sqlite_session.rollback()

    # CALCULATED requires both non-null score and coverage_verified=True.
    calculated_unverified = SafetyScore(
        video=video,
        assessment_scope="video",
        score=88.0,
        status="CALCULATED",
        coverage_verified=False,
        incident_count=1,
        component_penalties=base_penalties,
        score_version="0.1-provisional",
        explanation="invalid calculated score without verified coverage",
    )
    sqlite_session.add(calculated_unverified)
    with pytest.raises(IntegrityError):
        sqlite_session.commit()
    sqlite_session.rollback()

    calculated_null_score = SafetyScore(
        video=video,
        assessment_scope="video",
        score=None,
        status="CALCULATED",
        coverage_verified=True,
        incident_count=0,
        component_penalties=base_penalties,
        score_version="0.1-provisional",
        explanation="invalid null calculated score",
    )
    sqlite_session.add(calculated_null_score)
    with pytest.raises(IntegrityError):
        sqlite_session.commit()
    sqlite_session.rollback()

    valid_calculated = SafetyScore(
        video=video,
        assessment_scope="video",
        score=88.0,
        status="CALCULATED",
        coverage_verified=True,
        incident_count=1,
        component_penalties={**base_penalties, "zone_penalty": 12.0},
        score_version="0.1-provisional",
        explanation="valid calculated score",
    )
    sqlite_session.add(valid_calculated)
    sqlite_session.commit()
    assert valid_calculated.score == 88.0


def test_risk_assessment_enforces_coverage_and_null_invariants(sqlite_session: Session) -> None:
    video = Video(
        source_filename="risk.mp4",
        storage_path="uploads/risk.mp4",
        content_type="video/mp4",
        file_size_bytes=1024,
    )
    sqlite_session.add(video)
    sqlite_session.commit()

    # INSUFFICIENT_DATA must keep risk_score and severity_weighted_count NULL.
    zero_when_insufficient = RiskAssessment(
        video=video,
        zone_ref="ALL",
        risk_level="INSUFFICIENT_DATA",
        risk_score=0.0,
        incident_count=0,
        severity_weighted_count=0.0,
        contributors=["Assessment coverage has not been verified."],
        coverage_verified=False,
    )
    sqlite_session.add(zero_when_insufficient)
    with pytest.raises(IntegrityError):
        sqlite_session.commit()
    sqlite_session.rollback()

    # Non-INSUFFICIENT_DATA risk levels require verified coverage and non-null scores.
    high_unverified = RiskAssessment(
        video=video,
        zone_ref="ZONE_CRANE_01",
        risk_level="HIGH",
        risk_score=6.0,
        incident_count=2,
        severity_weighted_count=6.0,
        contributors=["unverified"],
        coverage_verified=False,
    )
    sqlite_session.add(high_unverified)
    with pytest.raises(IntegrityError):
        sqlite_session.commit()
    sqlite_session.rollback()

    # Valid verified empty-window INSUFFICIENT_DATA result (matches RecurringRiskEngine).
    verified_empty = RiskAssessment(
        video=video,
        zone_ref="ALL",
        risk_level="INSUFFICIENT_DATA",
        risk_score=None,
        incident_count=0,
        severity_weighted_count=None,
        contributors=["No confirmed incidents were supplied for this window."],
        coverage_verified=True,
    )
    valid_high = RiskAssessment(
        video=video,
        zone_ref="ZONE_CRANE_01",
        risk_level="HIGH",
        risk_score=6.0,
        incident_count=2,
        severity_weighted_count=6.0,
        contributors=["Repeated event types: RESTRICTED_ZONE_INTRUSION"],
        coverage_verified=True,
    )
    sqlite_session.add_all([verified_empty, valid_high])
    sqlite_session.commit()
    assert verified_empty.risk_score is None
    assert valid_high.risk_score == 6.0


def test_multiple_processing_jobs_per_video_supported(sqlite_session: Session) -> None:
    video = Video(
        source_filename="reprocess.mp4",
        storage_path="uploads/reprocess.mp4",
        content_type="video/mp4",
        file_size_bytes=2048,
    )
    job_1 = ProcessingJob(video=video, status="COMPLETED", coverage_verified=False)
    job_2 = ProcessingJob(video=video, status="RUNNING", coverage_verified=False)
    sqlite_session.add_all([video, job_1, job_2])
    sqlite_session.flush()

    det_1 = Detection(
        video=video,
        job=job_1,
        frame_index=0,
        timestamp_sec=0.0,
        class_raw="person",
        class_normalized="person",
        bbox_x1=10.0,
        bbox_y1=10.0,
        bbox_x2=100.0,
        bbox_y2=200.0,
        confidence=0.9,
    )
    det_2 = Detection(
        video=video,
        job=job_2,
        frame_index=0,
        timestamp_sec=0.0,
        class_raw="person",
        class_normalized="person",
        bbox_x1=12.0,
        bbox_y1=10.0,
        bbox_x2=102.0,
        bbox_y2=200.0,
        confidence=0.95,
    )
    inc_1 = Incident(
        video=video,
        job=job_1,
        event_key="VID|NO_HELMET|1|start=0.000",
        event_type="NO_HELMET",
        start_timestamp_sec=0.0,
        confirmed_timestamp_sec=1.0,
        duration_sec=1.0,
        severity="MEDIUM",
        confidence=0.85,
        explanation="job 1 incident",
    )
    score_1 = SafetyScore(
        video=video,
        job=job_1,
        assessment_scope="video",
        score=None,
        status="INSUFFICIENT_COVERAGE",
        coverage_verified=False,
        incident_count=0,
        component_penalties={"ppe_penalty": 0.0, "zone_penalty": 0.0, "proximity_penalty": 0.0, "behavior_penalty": 0.0, "recurrence_penalty": 0.0},
        score_version="0.1-provisional",
        explanation="job 1 score",
    )
    score_2 = SafetyScore(
        video=video,
        job=job_2,
        assessment_scope="video",
        score=92.0,
        status="CALCULATED",
        coverage_verified=True,
        incident_count=1,
        component_penalties={"ppe_penalty": 8.0, "zone_penalty": 0.0, "proximity_penalty": 0.0, "behavior_penalty": 0.0, "recurrence_penalty": 0.0},
        score_version="0.1-provisional",
        explanation="job 2 score",
    )
    sqlite_session.add_all([det_1, det_2, inc_1, score_1, score_2])
    sqlite_session.commit()

    assert len(video.processing_jobs) == 2
    assert job_1.detections == [det_1]
    assert job_2.detections == [det_2]
    assert job_1.incidents == [inc_1]
    assert job_2.incidents == []
    assert job_1.safety_scores == [score_1]
    assert job_2.safety_scores == [score_2]

    # Reprocessing cannot insert a duplicate confirmed incident for the same (video_id, event_key).
    dup_inc = Incident(
        video=video,
        job=job_2,
        event_key="VID|NO_HELMET|1|start=0.000",
        event_type="NO_HELMET",
        start_timestamp_sec=0.0,
        confirmed_timestamp_sec=1.0,
        duration_sec=1.0,
        severity="MEDIUM",
        confidence=0.9,
        explanation="duplicate from job 2",
    )
    sqlite_session.add(dup_inc)
    with pytest.raises(IntegrityError):
        sqlite_session.commit()
    sqlite_session.rollback()
