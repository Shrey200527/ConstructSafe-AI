"""Tests for Settings normalization and init_db additive-column repair."""

from __future__ import annotations

from pathlib import Path

import pytest
from app.core.config import Settings
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker

from backend.scripts.init_db import _ensure_additive_columns


def test_ai_model_weights_empty_string_is_unset() -> None:
    assert Settings(ai_model_weights="").ai_model_weights is None


def test_ai_model_weights_whitespace_is_unset() -> None:
    assert Settings(ai_model_weights="   ").ai_model_weights is None


def test_ai_model_weights_unset_is_none() -> None:
    assert Settings(ai_model_weights=None).ai_model_weights is None


def test_ai_model_weights_valid_path_preserved() -> None:
    settings = Settings(ai_model_weights="models/best.pt")
    assert settings.ai_model_weights is not None
    assert settings.ai_model_weights.as_posix() == "models/best.pt"


def test_ai_model_weights_env_empty_string_is_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AI_MODEL_WEIGHTS", "")
    assert Settings().ai_model_weights is None


def test_ai_model_weights_env_whitespace_is_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AI_MODEL_WEIGHTS", "  \t ")
    assert Settings().ai_model_weights is None


def test_ensure_additive_columns_repairs_stale_schema(tmp_path: Path) -> None:
    """A DB created before migration 003 gets analysis_metadata back."""
    from uuid import uuid4

    import app.db.models  # noqa: F401 — register models
    from app.db.base import Base
    from app.db.models import ProcessingJob, Video

    db_file = tmp_path / "stale.db"
    engine = create_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(engine)
    # Simulate a database created before the column existed.
    with engine.begin() as conn:
        conn.execute(
            text("ALTER TABLE processing_jobs DROP COLUMN analysis_metadata")
        )

    applied = _ensure_additive_columns(engine)
    assert applied == ["processing_jobs.analysis_metadata"]

    # Second run is a no-op (idempotent).
    assert _ensure_additive_columns(engine) == []

    # ORM refresh now works and metadata persists.
    session_factory = sessionmaker(bind=engine)
    video_id = uuid4()
    with session_factory() as db:
        db.add(
            Video(
                id=video_id,
                source_filename="clip.mp4",
                storage_path="clip.mp4",
                content_type="video/mp4",
                file_size_bytes=10,
            )
        )
        job = ProcessingJob(video_id=video_id, status="QUEUED", coverage_verified=False)
        db.add(job)
        db.commit()
        db.refresh(job)
        job_id = job.id
        job.analysis_metadata = {"limitations": ["no_pose"]}
        db.commit()

    with session_factory() as db:
        persisted = db.get(ProcessingJob, job_id)
        assert persisted is not None
        assert persisted.analysis_metadata == {"limitations": ["no_pose"]}

    inspector = inspect(engine)
    columns = {c["name"] for c in inspector.get_columns("processing_jobs")}
    assert "analysis_metadata" in columns
    engine.dispose()
