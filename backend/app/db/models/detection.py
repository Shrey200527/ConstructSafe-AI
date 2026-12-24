"""SQLAlchemy model for frame-level normalized detections (not incidents)."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..base import Base, BigIntPK, DoublePrecision, JSONBType, utc_now

if TYPE_CHECKING:
    from .processing_job import ProcessingJob
    from .video import Video


class Detection(Base):
    """Normalized frame-level detection emitted by upstream CV inference.

    Matches `ai/src/safety_intelligence/detection_adapter.py`:
    bounding boxes are `xyxy_pixels` in original source-frame coordinates.
    """

    __tablename__ = "detections"
    __table_args__ = (
        CheckConstraint("frame_index >= 0", name="frame_index_non_negative"),
        CheckConstraint("timestamp_sec >= 0", name="timestamp_non_negative"),
        CheckConstraint("bbox_x2 > bbox_x1", name="bbox_x_order"),
        CheckConstraint("bbox_y2 > bbox_y1", name="bbox_y_order"),
        CheckConstraint(
            "confidence >= 0 AND confidence <= 1",
            name="confidence_range",
        ),
        Index("ix_detections_video_frame", "video_id", "frame_index"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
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

    frame_index: Mapped[int] = mapped_column(Integer, nullable=False)
    timestamp_sec: Mapped[float] = mapped_column(DoublePrecision, nullable=False)
    class_raw: Mapped[str] = mapped_column(String(64), nullable=False)
    class_normalized: Mapped[str] = mapped_column(String(64), nullable=False)

    bbox_x1: Mapped[float] = mapped_column(DoublePrecision, nullable=False)
    bbox_y1: Mapped[float] = mapped_column(DoublePrecision, nullable=False)
    bbox_x2: Mapped[float] = mapped_column(DoublePrecision, nullable=False)
    bbox_y2: Mapped[float] = mapped_column(DoublePrecision, nullable=False)

    confidence: Mapped[float] = mapped_column(DoublePrecision, nullable=False)
    # Stored as string to safely accept int | str | None track IDs.
    track_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)

    # [PROVISIONAL] Reserved for future upstream metadata (e.g., class_id, occlusion flags).
    extra_metadata: Mapped[dict[str, Any]] = mapped_column(
        JSONBType,
        nullable=False,
        default=dict,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        server_default=func.now(),
    )

    video: Mapped[Video] = relationship(back_populates="detections")
    job: Mapped[ProcessingJob | None] = relationship(back_populates="detections")
