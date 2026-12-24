"""SQLAlchemy model for configured site safety zones."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import Boolean, CheckConstraint, DateTime, String, Uuid, func, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..base import Base, JSONBType, utc_now

if TYPE_CHECKING:
    from .incident import Incident
    from .risk_assessment import RiskAssessment
    from .safety_score import SafetyScore


class Zone(Base):
    """Normalized [0, 1] polygon zone matching `ai/src/safety_intelligence/schemas.py::Zone`."""

    __tablename__ = "zones"
    __table_args__ = (
        CheckConstraint(
            "criticality IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')",
            name="valid_criticality",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    # Domain identifier passed to SafetyIntelligencePipeline (e.g., MACHINE_CRANE_01).
    zone_id: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    zone_type: Mapped[str] = mapped_column(String(64), nullable=False)
    criticality: Mapped[str] = mapped_column(String(16), nullable=False)
    # List of [x, y] normalized coordinate pairs in [0, 1].
    polygon: Mapped[list[list[float]]] = mapped_column(JSONBType, nullable=False)

    # [PROVISIONAL] Optional site grouping pending Member 4 alignment.
    site_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=true(),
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

    incidents: Mapped[list[Incident]] = relationship(back_populates="zone")
    safety_scores: Mapped[list[SafetyScore]] = relationship(back_populates="zone")
    risk_assessments: Mapped[list[RiskAssessment]] = relationship(back_populates="zone")
