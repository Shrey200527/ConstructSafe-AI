"""SQLAlchemy model for asynchronous video processing jobs."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    Uuid,
    false,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..base import Base, DoublePrecision, utc_now

if TYPE_CHECKING:
    from .detection import Detection
    from .incident import Incident
    from .risk_assessment import RiskAssessment
    from .safety_score import SafetyScore
    from .video import Video

# [PROVISIONAL] Confirm final job status enum with Member 4.
PROCESSING_JOB_STATUSES = (
    "QUEUED",
    "RUNNING",
    "COMPLETED",
    "FAILED",
    "CANCELLED",
)


class ProcessingJob(Base):
    """Tracks execution state and provenance for a video analysis run."""

    __tablename__ = "processing_jobs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('QUEUED', 'RUNNING', 'COMPLETED', 'FAILED', 'CANCELLED')",
            name="valid_status",
        ),
        CheckConstraint(
            "progress_pct IS NULL OR (progress_pct >= 0 AND progress_pct <= 100)",
            name="progress_range",
        ),
        CheckConstraint("frames_processed >= 0", name="frames_processed_non_negative"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    video_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("videos.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # [PROVISIONAL] Status/stage/progress contract pending Member 4 sign-off.
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="QUEUED",
        server_default="QUEUED",
        index=True,
    )
    stage: Mapped[str | None] = mapped_column(String(64), nullable=True)
    progress_pct: Mapped[float | None] = mapped_column(DoublePrecision, nullable=True)

    # Mirrors SafetyIntelligencePipeline.finalize(coverage_verified=...).
    coverage_verified: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=false(),
    )
    frames_processed: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )

    # [PROVISIONAL] Error envelope codes pending Member 4 confirmation.
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    # [PROVISIONAL] Model provenance pending Member 1 v1 inference PR merge.
    model_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    model_version: Mapped[str | None] = mapped_column(String(150), nullable=True)
    pipeline_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
        # Compact video-level diagnostics from the safety intelligence workflow.
    analysis_metadata: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
        server_default=func.now(),
    )

    video: Mapped[Video] = relationship(back_populates="processing_jobs")
    detections: Mapped[list[Detection]] = relationship(back_populates="job")
    incidents: Mapped[list[Incident]] = relationship(back_populates="job")
    safety_scores: Mapped[list[SafetyScore]] = relationship(back_populates="job")
    risk_assessments: Mapped[list[RiskAssessment]] = relationship(back_populates="job")
