"""Pydantic schemas for provisional job result ingestion and status reporting.

[PROVISIONAL — AUTH REQUIRED BEFORE PRODUCTION/MERGE]
These contracts mirror Member 2's `SafetyIntelligencePipeline.finalize()`
output (`ai/src/safety_intelligence/schemas.py`) verbatim and have NOT been
reviewed by Members 1, 2 or 4 yet.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .common import UTCDatetime

# Mirrors PROCESSING_JOB_STATUSES in app.db.models.processing_job.
JobStatusValue = Literal["QUEUED", "RUNNING", "COMPLETED", "FAILED", "CANCELLED"]
IncidentSeverity = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
SafetyScoreStatus = Literal["INSUFFICIENT_COVERAGE", "CALCULATED"]
RiskLevel = Literal["INSUFFICIENT_DATA", "LOW", "MEDIUM", "HIGH"]

StrictFloat = Annotated[float, Field(allow_inf_nan=False)]


class IngestedIncidentPayload(BaseModel):
    """One entry of `finalize()["incidents"]` — `ConfirmedIncident.to_dict()`.

    `incident_id` is Member 2's temporary `INC-...` identifier and is stored
    as `source_incident_id`; the backend assigns the canonical UUID primary key.
    `video_id` is preserved for traceability but is NEVER used as a foreign key —
    the canonical video UUID is resolved from the processing job.
    """

    model_config = ConfigDict(allow_inf_nan=False)

    incident_id: str = Field(min_length=1, max_length=64)
    event_key: str = Field(min_length=1, max_length=255)
    video_id: str = Field(min_length=1, max_length=150)
    event_type: str = Field(min_length=1, max_length=64)
    track_id: int | Annotated[str, Field(max_length=64)] | None = None
    zone_id: str | None = Field(default=None, max_length=100)
    start_timestamp_sec: StrictFloat = Field(ge=0)
    confirmed_timestamp_sec: StrictFloat = Field(ge=0)
    duration_sec: StrictFloat = Field(ge=0)
    severity: IncidentSeverity
    confidence: StrictFloat = Field(ge=0, le=1)
    evidence_frame_index: int | None = Field(default=None, ge=0)
    explanation: str = Field(min_length=1)
    factors: dict[str, Any] = Field(default_factory=dict)
    # Lifecycle status emitted by Member 2 ("OPEN"); transitions are backend-owned.
    status: str = Field(default="OPEN", min_length=1, max_length=32)

    @model_validator(mode="after")
    def _check_timestamps(self) -> IngestedIncidentPayload:
        if self.confirmed_timestamp_sec < self.start_timestamp_sec:
            raise ValueError("confirmed_timestamp_sec cannot precede start_timestamp_sec")
        return self


class SafetyScorePayload(BaseModel):
    """`finalize()["safety_score"]` — `SafetyScoreResult.to_dict()` verbatim."""

    model_config = ConfigDict(allow_inf_nan=False)

    score: StrictFloat | None = Field(default=None, ge=0, le=100)
    status: SafetyScoreStatus
    assessment_scope: str = Field(min_length=1, max_length=32)
    scope_id: str | None = Field(default=None, max_length=150)
    incident_count: int = Field(ge=0)
    component_penalties: dict[str, float] = Field(default_factory=dict)
    score_version: str = Field(min_length=1, max_length=64)
    explanation: str = Field(min_length=1)

    @model_validator(mode="after")
    def _check_score_status_consistency(self) -> SafetyScorePayload:
        # Mirrors DB check constraint `score_matches_status` on safety_scores.
        if self.status == "INSUFFICIENT_COVERAGE" and self.score is not None:
            raise ValueError("score must be null when status is INSUFFICIENT_COVERAGE")
        if self.status == "CALCULATED" and self.score is None:
            raise ValueError("score is required when status is CALCULATED")
        return self


class RiskAssessmentPayload(BaseModel):
    """One entry of `finalize()["risk_assessments"]` — `RiskAssessment.to_dict()`.

    `zone_id` is stored verbatim in `zone_ref`, including the sentinel values
    "ALL" and "UNASSIGNED"; no fake zone records are created for sentinels.
    """

    model_config = ConfigDict(allow_inf_nan=False)

    zone_id: str = Field(min_length=1, max_length=100)
    risk_level: RiskLevel
    risk_score: StrictFloat | None = Field(default=None, ge=0)
    incident_count: int = Field(ge=0)
    severity_weighted_count: StrictFloat | None = Field(default=None, ge=0)
    contributors: list[str] = Field(default_factory=list)
    method: str = Field(default="RULE_BASED_RECURRENT_RISK", min_length=1, max_length=64)

    @model_validator(mode="after")
    def _check_risk_score_consistency(self) -> RiskAssessmentPayload:
        # Mirrors DB check constraint `risk_score_matches_level` on risk_assessments.
        if self.risk_level == "INSUFFICIENT_DATA":
            if self.risk_score is not None or self.severity_weighted_count is not None:
                raise ValueError(
                    "risk_score and severity_weighted_count must be null "
                    "when risk_level is INSUFFICIENT_DATA"
                )
        elif self.risk_score is None or self.severity_weighted_count is None:
            raise ValueError(
                "risk_score and severity_weighted_count are required "
                "when risk_level is not INSUFFICIENT_DATA"
            )
        return self


class FinalizeResultPayload(BaseModel):
    """`SafetyIntelligencePipeline.finalize()` return value, verbatim."""

    model_config = ConfigDict(allow_inf_nan=False)

    video_id: str = Field(min_length=1, max_length=150)
    incidents: list[IngestedIncidentPayload] = Field(default_factory=list)
    safety_score: SafetyScorePayload
    risk_assessments: list[RiskAssessmentPayload] = Field(default_factory=list)


class JobResultsRequest(BaseModel):
    """[PROVISIONAL — AUTH REQUIRED BEFORE PRODUCTION/MERGE]

    Envelope around `finalize()` output. `coverage_verified`, window bounds and
    provenance fields are worker-supplied because `finalize()` does not emit them.
    """

    model_config = ConfigDict(allow_inf_nan=False)

    coverage_verified: bool
    frames_processed: int = Field(ge=0)
    window_start_sec: StrictFloat | None = Field(default=None, ge=0)
    window_end_sec: StrictFloat | None = Field(default=None, ge=0)
    # Accepted for forward compatibility; no DB column exists yet.
    final_timestamp_sec: StrictFloat | None = Field(default=None, ge=0)
    model_name: str | None = Field(default=None, max_length=150)
    model_version: str | None = Field(default=None, max_length=150)
    pipeline_version: str | None = Field(default=None, max_length=64)
    result: FinalizeResultPayload

    @model_validator(mode="after")
    def _check_window_order(self) -> JobResultsRequest:
        if (
            self.window_start_sec is not None
            and self.window_end_sec is not None
            and self.window_end_sec < self.window_start_sec
        ):
            raise ValueError("window_end_sec cannot precede window_start_sec")
        return self


class JobResultsResponse(BaseModel):
    """HTTP 200/202 response payload for `POST /api/v1/jobs/{job_id}/results`."""

    job_id: UUID
    video_id: UUID
    status: str
    incidents_created: int
    incidents_skipped_duplicates: int
    safety_score_id: UUID | None = None
    risk_assessment_ids: list[UUID] = Field(default_factory=list)
    # True when the job was already COMPLETED and this submission was a no-op replay.
    replayed: bool = False
    completed_at: UTCDatetime | None = None


class JobStatusUpdateRequest(BaseModel):
    """[PROVISIONAL — AUTH REQUIRED BEFORE PRODUCTION/MERGE]

    Worker progress/lifecycle heartbeat for `POST /api/v1/jobs/{job_id}/status`.
    `COMPLETED` is intentionally NOT settable here — completion is owned by the
    results-ingestion endpoint so results and job state commit atomically.
    """

    model_config = ConfigDict(allow_inf_nan=False)

    status: JobStatusValue | None = None
    stage: str | None = Field(default=None, max_length=64)
    progress_pct: StrictFloat | None = Field(default=None, ge=0, le=100)
    frames_processed: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def _require_at_least_one_field(self) -> JobStatusUpdateRequest:
        if (
            self.status is None
            and self.stage is None
            and self.progress_pct is None
            and self.frames_processed is None
        ):
            raise ValueError("At least one of status, stage, progress_pct or frames_processed is required.")
        return self
