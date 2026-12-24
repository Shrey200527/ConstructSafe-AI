"""SQLAlchemy model for persisted generated safety reports."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from ..base import Base, utc_now

REPORT_TYPES = (
    "SAFETY_SUMMARY",
    "INCIDENT_ANALYSIS",
    "ZONE_RISK_ASSESSMENT",
    "VIDEO_PROCESSING",
)
REPORT_FORMATS = ("PDF", "CSV")
REPORT_STATUSES = ("COMPLETED", "FAILED")


class Report(Base):
    """Metadata record for a generated PDF or CSV report stored privately on disk."""

    __tablename__ = "reports"
    __table_args__ = (
        CheckConstraint(
            "report_type IN ('SAFETY_SUMMARY', 'INCIDENT_ANALYSIS', "
            "'ZONE_RISK_ASSESSMENT', 'VIDEO_PROCESSING')",
            name="valid_report_type",
        ),
        CheckConstraint(
            "output_format IN ('PDF', 'CSV')",
            name="valid_report_format",
        ),
        CheckConstraint(
            "status IN ('COMPLETED', 'FAILED')",
            name="valid_report_status",
        ),
        CheckConstraint("record_count >= 0", name="non_negative_record_count"),
        CheckConstraint(
            "file_size_bytes IS NULL OR file_size_bytes >= 0",
            name="non_negative_file_size",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    report_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    output_format: Mapped[str] = mapped_column(String(8), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    filters: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    storage_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    content_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    file_size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    record_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    coverage_status: Mapped[str] = mapped_column(String(64), nullable=False, default="NO_DATA")
    error_message: Mapped[str | None] = mapped_column(String(500), nullable=True)
    generated_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        server_default=func.now(),
        index=True,
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
