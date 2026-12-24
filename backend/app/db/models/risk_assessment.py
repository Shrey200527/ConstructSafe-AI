"""SQLAlchemy model for rule-based recurring-risk assessment snapshots."""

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


class RiskAssessment(Base):
    """Persisted `RiskAssessment.to_dict()` snapshot.

    Note: DB column `zone_ref` maps to Member 2's JSON field `zone_id` verbatim,
    including sentinel values `"ALL"` and `"UNASSIGNED"` when no specific zone applies.
    """

    __tablename__ = "risk_assessments"
    __table_args__ = (
        CheckConstraint(
            "risk_level IN ('INSUFFICIENT_DATA', 'LOW', 'MEDIUM', 'HIGH')",
            name="valid_risk_level",
        ),
        CheckConstraint(
            "(risk_level = 'INSUFFICIENT_DATA' AND risk_score IS NULL "
            "AND severity_weighted_count IS NULL) "
            "OR (risk_level != 'INSUFFICIENT_DATA' AND risk_score IS NOT NULL "
            "AND severity_weighted_count IS NOT NULL)",
            name="risk_score_matches_level",
        ),
        CheckConstraint(
            "risk_level = 'INSUFFICIENT_DATA' OR coverage_verified",
            name="assessed_risk_requires_coverage",
        ),
        CheckConstraint(
            "risk_score IS NULL OR risk_score >= 0",
            name="risk_score_non_negative",
        ),
        CheckConstraint("incident_count >= 0", name="incident_count_non_negative"),
        CheckConstraint(
            "severity_weighted_count IS NULL OR severity_weighted_count >= 0",
            name="severity_weighted_non_negative",
        ),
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

    # [PROVISIONAL column name] Serializes to API field `zone_id` ("ALL", "UNASSIGNED", or zone code).
    zone_ref: Mapped[str] = mapped_column(String(100), nullable=False)
    risk_level: Mapped[str] = mapped_column(String(32), nullable=False)
    risk_score: Mapped[float | None] = mapped_column(DoublePrecision, nullable=True)
    incident_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )
    severity_weighted_count: Mapped[float | None] = mapped_column(DoublePrecision, nullable=True)
    contributors: Mapped[list[str]] = mapped_column(
        JSONBType,
        nullable=False,
        default=list,
    )
    method: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default="RULE_BASED_RECURRENT_RISK",
        server_default="RULE_BASED_RECURRENT_RISK",
    )
    coverage_verified: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=false(),
    )
    window_start_sec: Mapped[float | None] = mapped_column(DoublePrecision, nullable=True)
    window_end_sec: Mapped[float | None] = mapped_column(DoublePrecision, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        server_default=func.now(),
    )

    video: Mapped[Video | None] = relationship(back_populates="risk_assessments")
    zone: Mapped[Zone | None] = relationship(back_populates="risk_assessments")
    job: Mapped[ProcessingJob | None] = relationship(back_populates="risk_assessments")
