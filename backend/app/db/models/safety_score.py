"""SQLAlchemy model for Safety Score assessment snapshots."""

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
    String,
    Text,
    Uuid,
    false,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..base import Base, DoublePrecision, JSONBType, utc_now

if TYPE_CHECKING:
    from .processing_job import ProcessingJob
    from .video import Video
    from .zone import Zone


class SafetyScore(Base):
    """Persisted `SafetyScoreResult.to_dict()` snapshot.

    `score` must remain NULL when `status == 'INSUFFICIENT_COVERAGE'`.
    """

    __tablename__ = "safety_scores"
    __table_args__ = (
        CheckConstraint(
            "score IS NULL OR (score >= 0 AND score <= 100)",
            name="score_range",
        ),
        CheckConstraint(
            "status IN ('INSUFFICIENT_COVERAGE', 'CALCULATED')",
            name="valid_status",
        ),
        CheckConstraint(
            "(status = 'INSUFFICIENT_COVERAGE' AND score IS NULL) "
            "OR (status = 'CALCULATED' AND score IS NOT NULL)",
            name="score_matches_status",
        ),
        CheckConstraint(
            "status != 'CALCULATED' OR coverage_verified",
            name="calculated_requires_coverage",
        ),
        CheckConstraint("incident_count >= 0", name="incident_count_non_negative"),
        CheckConstraint(
            "window_start_sec IS NULL OR window_start_sec >= 0",
            name="window_start_non_negative",
        ),
        CheckConstraint(
            "window_end_sec IS NULL OR window_start_sec IS NULL OR window_end_sec >= window_start_sec",
            name="window_order",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    video_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("videos.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    zone_pk: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("zones.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    job_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("processing_jobs.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    assessment_scope: Mapped[str] = mapped_column(String(32), nullable=False)
    scope_id: Mapped[str | None] = mapped_column(String(150), nullable=True)

    score: Mapped[float | None] = mapped_column(DoublePrecision, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    coverage_verified: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=false(),
    )
    incident_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )
    component_penalties: Mapped[dict[str, float]] = mapped_column(JSONBType, nullable=False)
    score_version: Mapped[str] = mapped_column(String(64), nullable=False)

    window_start_sec: Mapped[float | None] = mapped_column(DoublePrecision, nullable=True)
    window_end_sec: Mapped[float | None] = mapped_column(DoublePrecision, nullable=True)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        server_default=func.now(),
    )

    video: Mapped[Video | None] = relationship(back_populates="safety_scores")
    zone: Mapped[Zone | None] = relationship(back_populates="safety_scores")
    job: Mapped[ProcessingJob | None] = relationship(back_populates="safety_scores")
