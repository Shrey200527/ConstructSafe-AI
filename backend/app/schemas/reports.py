"""Pydantic schemas for real database-backed report generation and history."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

from .common import UTCDatetime

ReportType = Literal[
    "SAFETY_SUMMARY",
    "INCIDENT_ANALYSIS",
    "ZONE_RISK_ASSESSMENT",
    "VIDEO_PROCESSING",
]
ReportFormat = Literal["PDF", "CSV"]
ReportStatus = Literal["COMPLETED", "FAILED"]
SeverityFilter = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]


class ReportGenerateRequest(BaseModel):
    """Input payload for POST /api/v1/reports."""

    report_type: ReportType
    output_format: ReportFormat = "PDF"
    title: str | None = Field(default=None, max_length=200)
    date_from: date | None = None
    date_to: date | None = None
    site_name: str | None = Field(default=None, max_length=150)
    zone_id: str | None = Field(default=None, max_length=100)
    severity: SeverityFilter | None = None
    video_id: UUID | None = None

    @field_validator("title", "site_name", "zone_id")
    @classmethod
    def _strip_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None

    @model_validator(mode="after")
    def _validate_date_range(self) -> ReportGenerateRequest:
        if (
            self.date_from is not None
            and self.date_to is not None
            and self.date_to < self.date_from
        ):
            raise ValueError("date_to cannot precede date_from.")
        return self


class ReportResponse(BaseModel):
    """Public report metadata (never exposes internal filesystem paths)."""

    report_id: UUID
    report_type: ReportType
    output_format: ReportFormat
    title: str
    status: ReportStatus
    filters: dict[str, Any]
    content_type: str | None = None
    file_size_bytes: int | None = None
    record_count: int
    coverage_status: str
    error_message: str | None = None
    download_url: str | None = None
    generated_by_user_id: UUID | None = None
    created_at: UTCDatetime
    completed_at: UTCDatetime | None = None


class ReportListResponse(BaseModel):
    """Paginated report history response."""

    items: list[ReportResponse]
    total: int
    limit: int
    offset: int
    generated_at: datetime | None = None
