"""Pydantic schemas for processing job retrieval API responses (DRAFT contract)."""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel

from .common import ResultSummary, UTCDatetime

from typing import Any

class JobErrorDetail(BaseModel):
    """[PROVISIONAL] Safe error information stored on a failed ProcessingJob."""

    code: str | None = None
    message: str | None = None


class JobDetailResponse(BaseModel):
    """HTTP 200 response payload for `GET /api/v1/jobs/{job_id}` (DRAFT)."""

    job_id: UUID
    video_id: UUID
    # [PROVISIONAL] Status/stage/progress contract pending Member 4 confirmation.
    status: str
    stage: str | None = None
    progress_pct: float | None = None
    frames_processed: int
    coverage_verified: bool
    error: JobErrorDetail | None = None
    # [PROVISIONAL] Derived strictly from persisted rows; None when no results exist yet.
    result_summary: ResultSummary | None = None
    created_at: UTCDatetime
    started_at: UTCDatetime | None = None
    completed_at: UTCDatetime | None = None
    updated_at: UTCDatetime
    analysis_metadata: dict[str, Any] | None = None