"""Pydantic schemas for Safety Analytics read APIs."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

TimeBucket = Literal["day", "week", "month"]
AnalyticsCoverageStatus = Literal["CALCULATED", "INSUFFICIENT_COVERAGE", "NO_DATA"]


class AnalyticsSummaryResponse(BaseModel):
    confirmed_incident_count: int
    severity_counts: dict[str, int] = Field(default_factory=dict)
    event_type_counts: dict[str, int] = Field(default_factory=dict)
    latest_safety_score: float | None = None
    average_verified_safety_score: float | None = None
    coverage_status: AnalyticsCoverageStatus
    high_risk_zone_count: int
    assessment_count: int
    # Explicitly false until a verified total-worker denominator exists.
    ppe_compliance_available: bool = False


class TrendPoint(BaseModel):
    bucket: str
    value: float
    count: int


class AnalyticsTrendsResponse(BaseModel):
    bucket: TimeBucket
    incident_series: list[TrendPoint] = Field(default_factory=list)
    safety_score_series: list[TrendPoint] = Field(default_factory=list)


class EventTypeBreakdownResponse(BaseModel):
    total_confirmed_incidents: int
    event_type_counts: dict[str, int] = Field(default_factory=dict)
    ppe_compliance_available: bool = False


class ZoneRiskItem(BaseModel):
    zone_id: str
    name: str | None = None
    incident_count: int
    safety_score: float | None = None
    safety_score_status: str | None = None
    risk_level: str | None = None
    risk_score: float | None = None
    coverage_verified: bool | None = None


class ZoneRiskResponse(BaseModel):
    items: list[ZoneRiskItem] = Field(default_factory=list)
    total: int
    limit: int
    offset: int


class AnalyticsCoverageResponse(BaseModel):
    total_jobs: int
    completed_jobs: int
    verified_score_count: int
    insufficient_coverage_score_count: int
    verified_risk_count: int
    insufficient_data_risk_count: int
    safety_score_status: str
    risk_status: str
    ppe_compliance_available: bool = False
