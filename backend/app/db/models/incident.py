"""SQLAlchemy model for confirmed safety incidents (never raw candidate events)."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..base import Base, DoublePrecision, JSONBType, utc_now

if TYPE_CHECKING:
    from .processing_job import ProcessingJob
    from .video import Video
    from .zone import Zone


class Incident(Base):
    """Persisted `ConfirmedIncident.to_dict()` emitted by Member 2 Safety Intelligence."""

    __tablename__ = "incidents"
    __table_args__ = (
        UniqueConstraint("video_id", "event_key", name="uq_incidents_video_event_key"),
        CheckConstraint("start_timestamp_sec >= 0", name="start_timestamp_non_negative"),
        CheckConstraint(
            "confirmed_timestamp_sec >= start_timestamp_sec",
            name="confirmed_after_start",
        ),
        CheckConstraint("duration_sec >= 0", name="duration_non_negative"),
        CheckConstraint(
            "severity IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')",
            name="valid_severity",
        ),
        CheckConstraint(
            "confidence >= 0 AND confidence <= 1",
            name="confidence_range",
        ),
        CheckConstraint(
            "evidence_frame_index IS NULL OR evidence_frame_index >= 0",
            name="evidence_frame_non_negative",
        ),
        Index("ix_incidents_severity_status", "severity", "status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    # [PROVISIONAL naming] Retains Member 2's temporary `incident_id` (`INC-...`).
    source_incident_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)

    video_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("videos.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    job_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("processing_jobs.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    zone_pk: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("zones.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    # Preserved Member 2 `zone_id` string (nullable for non-zone events like NO_HELMET).
    zone_id: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)

    # Opaque unique occurrence key from Member 2 (`TemporallyConfirmedEvent.occurrence_key`).
    event_key: Mapped[str] = mapped_column(String(255), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    # Stored as string to safely accept int | str | None track IDs.
    track_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)

    start_timestamp_sec: Mapped[float] = mapped_column(DoublePrecision, nullable=False)
    confirmed_timestamp_sec: Mapped[float] = mapped_column(DoublePrecision, nullable=False)
    duration_sec: Mapped[float] = mapped_column(DoublePrecision, nullable=False)

    severity: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    confidence: Mapped[float] = mapped_column(DoublePrecision, nullable=False)
    evidence_frame_index: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # [PROVISIONAL] Relative path under EVIDENCE_STORAGE_DIR once frame extraction is built.
    evidence_storage_path: Mapped[str | None] = mapped_column(Text, nullable=True)

    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    factors: Mapped[dict[str, Any]] = mapped_column(
        JSONBType,
        nullable=False,
        default=dict,
    )

    # [PROVISIONAL] Separate from lifecycle `status`; read by SafetyScoreEngine & RecurringRiskEngine.
    confirmation_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="CONFIRMED",
        server_default="CONFIRMED",
    )
    # Initial value emitted by Member 2 is "OPEN". Further transitions are [PROVISIONAL] pending Member 4.
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="OPEN",
        server_default="OPEN",
        index=True,
    )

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

    video: Mapped[Video] = relationship(back_populates="incidents")
    job: Mapped[ProcessingJob | None] = relationship(back_populates="incidents")
    zone: Mapped[Zone | None] = relationship(back_populates="incidents")
