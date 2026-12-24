"""SQLAlchemy model for uploaded recorded site videos."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Integer,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..base import Base, DoublePrecision, utc_now

if TYPE_CHECKING:
    from .detection import Detection
    from .incident import Incident
    from .processing_job import ProcessingJob
    from .risk_assessment import RiskAssessment
    from .safety_score import SafetyScore


class Video(Base):
    """Metadata and storage reference for an uploaded recorded video.

    Provisional / deferred fields not yet added as columns:
    - `sha256_checksum` (optional integrity/dedup hash)
    - `video_code` (short display ID pending Member 1/2 confirmation on UUID vs VID_001)
    """

    __tablename__ = "videos"
    __table_args__ = (
        CheckConstraint("file_size_bytes > 0", name="file_size_positive"),
        CheckConstraint(
            "duration_sec IS NULL OR duration_sec >= 0",
            name="duration_non_negative",
        ),
        CheckConstraint(
            "frame_width IS NULL OR frame_width > 0",
            name="frame_width_positive",
        ),
        CheckConstraint(
            "frame_height IS NULL OR frame_height > 0",
            name="frame_height_positive",
        ),
        CheckConstraint("fps IS NULL OR fps > 0", name="fps_positive"),
        CheckConstraint(
            "frame_count IS NULL OR frame_count >= 0",
            name="frame_count_non_negative",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    source_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    # [PROVISIONAL] Server-side path relative to configured VIDEO_UPLOAD_DIR.
    storage_path: Mapped[str] = mapped_column(Text, nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)

    duration_sec: Mapped[float | None] = mapped_column(DoublePrecision, nullable=True)
    frame_width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    frame_height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fps: Mapped[float | None] = mapped_column(DoublePrecision, nullable=True)
    frame_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bbox_format: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="xyxy_pixels",
        server_default="xyxy_pixels",
    )

    # [PROVISIONAL] Confirm optional upload metadata fields with Member 4.
    site_name: Mapped[str | None] = mapped_column(String(150), nullable=True)

    uploaded_at: Mapped[datetime] = mapped_column(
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

    processing_jobs: Mapped[list[ProcessingJob]] = relationship(
        back_populates="video",
        cascade="all, delete-orphan",
    )
    detections: Mapped[list[Detection]] = relationship(
        back_populates="video",
        cascade="all, delete-orphan",
    )
    incidents: Mapped[list[Incident]] = relationship(
        back_populates="video",
        cascade="all, delete-orphan",
    )
    safety_scores: Mapped[list[SafetyScore]] = relationship(
        back_populates="video",
        cascade="all, delete-orphan",
    )
    risk_assessments: Mapped[list[RiskAssessment]] = relationship(
        back_populates="video",
        cascade="all, delete-orphan",
    )
