"""Pydantic schemas for video upload and retrieval API responses (DRAFT contract)."""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel

from .common import ResultSummary, SafetyScoreSummary, UTCDatetime


class VideoUploadLinks(BaseModel):
    """Relative API links for the uploaded video and its queued processing job."""

    video: str
    job: str


class VideoUploadResponse(BaseModel):
    """HTTP 202 response payload for `POST /api/v1/videos`."""

    video_id: UUID
    job_id: UUID
    # [PROVISIONAL] Represents initial processing job status ("QUEUED").
    status: str
    source_filename: str
    content_type: str
    file_size_bytes: int
    uploaded_at: UTCDatetime
    links: VideoUploadLinks


class LatestJobSummary(BaseModel):
    """[PROVISIONAL] Summary of a video's most recent ProcessingJob."""

    job_id: UUID
    status: str
    stage: str | None = None
    progress_pct: float | None = None
    coverage_verified: bool
    updated_at: UTCDatetime


class VideoDetailResponse(BaseModel):
    """HTTP 200 response payload for `GET /api/v1/videos/{video_id}` (DRAFT)."""

    video_id: UUID
    source_filename: str
    content_type: str
    file_size_bytes: int
    bbox_format: str
    duration_sec: float | None = None
    frame_width: int | None = None
    frame_height: int | None = None
    fps: float | None = None
    frame_count: int | None = None
    # [PROVISIONAL] Optional site label pending Member 4 confirmation.
    site_name: str | None = None
    uploaded_at: UTCDatetime
    latest_job: LatestJobSummary | None = None
    # [PROVISIONAL] Derived strictly from persisted rows; None when nothing is persisted yet.
    summary: ResultSummary | None = None


class VideoListItem(BaseModel):
    """Summary row for `GET /api/v1/videos`."""

    video_id: UUID
    source_filename: str
    content_type: str
    file_size_bytes: int
    site_name: str | None = None
    uploaded_at: UTCDatetime
    latest_job: LatestJobSummary | None = None
    confirmed_incident_count: int = 0
    safety_score: SafetyScoreSummary | None = None


class VideoListResponse(BaseModel):
    """Paginated response payload for `GET /api/v1/videos`."""

    items: list[VideoListItem]
    total: int
    limit: int
    offset: int
