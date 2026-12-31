"""Video upload API router (DRAFT contract — pending team review)."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...core.auth import require_roles
from ...core.config import Settings, get_settings
from ...core.errors import AppAPIError
from ...db.models import Incident, ProcessingJob, RiskAssessment, SafetyScore, Video
from ...db.session import get_db
from ...schemas.common import ResultSummary, SafetyScoreSummary
from ...schemas.videos import (
    LatestJobSummary,
    VideoDetailResponse,
    VideoListItem,
    VideoListResponse,
    VideoUploadLinks,
    VideoUploadResponse,
)
from ...services.object_storage import get_object_storage
from ...services.video_storage import delete_uploaded_file, stream_upload_to_disk

router = APIRouter(prefix="/videos", tags=["videos"])


@router.post(
    "",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=VideoUploadResponse,
    dependencies=[Depends(require_roles("ADMIN", "SAFETY_OFFICER"))],
)
async def upload_video(
    file: Annotated[UploadFile, File()],
    db: Annotated[Session, Depends(get_db)],
    app_settings: Annotated[Settings, Depends(get_settings)],
    site_name: Annotated[str | None, Form()] = None,
) -> VideoUploadResponse:
    """Validate and store a recorded video, then enqueue a QUEUED processing job.

    Note: AI inference and background processing are intentionally NOT started here.
    `site_name` remains provisional pending Member 4 contract confirmation.
    """
    cleaned_site_name: str | None = None
    if site_name is not None:
        stripped = site_name.strip()
        if len(stripped) > 150:
            raise AppAPIError(
                status_code=422,
                code="VALIDATION_ERROR",
                message="site_name must not exceed 150 characters.",
                details={"max_length": 150, "received_length": len(stripped)},
            )
        cleaned_site_name = stripped or None

    video_id = uuid4()
    upload_dir = app_settings.resolve_path(app_settings.video_upload_dir)

    stored = await stream_upload_to_disk(
        upload=file,
        video_id=video_id,
        upload_dir=upload_dir,
        max_file_size_bytes=app_settings.max_video_upload_size_bytes,
    )

    video = Video(
        id=video_id,
        source_filename=stored.source_filename,
        storage_path=stored.storage_filename,
        content_type=stored.content_type,
        file_size_bytes=stored.file_size_bytes,
        site_name=cleaned_site_name,
    )
    job = ProcessingJob(
        video_id=video_id,
        status="QUEUED",
        coverage_verified=False,
    )

    try:
        if app_settings.storage_backend == "neon":
            storage = get_object_storage(app_settings)
            storage.put_file(
                stored.absolute_path,
                f"raw/uploads/{stored.storage_filename}",
                content_type=stored.content_type,
            )
            delete_uploaded_file(stored.absolute_path)

        db.add(video)
        db.add(job)
        db.commit()
        db.refresh(video)
        db.refresh(job)
    except Exception as exc:
        db.rollback()
        delete_uploaded_file(stored.absolute_path)
        if app_settings.storage_backend == "neon":
            try:
                get_object_storage(app_settings).delete_object(
                    f"raw/uploads/{stored.storage_filename}"
                )
            except Exception:
                pass
        raise AppAPIError(
            status_code=500,
            code="INTERNAL_ERROR",
            message="Failed to save uploaded video metadata.",
            details={},
        ) from exc

    api_prefix = app_settings.api_v1_prefix.rstrip("/")
    return VideoUploadResponse(
        video_id=video.id,
        job_id=job.id,
        status=job.status,
        source_filename=video.source_filename,
        content_type=video.content_type,
        file_size_bytes=video.file_size_bytes,
        uploaded_at=video.uploaded_at,
        links=VideoUploadLinks(
            video=f"{api_prefix}/videos/{video.id}",
            job=f"{api_prefix}/jobs/{job.id}",
        ),
    )


@router.get(
    "",
    status_code=status.HTTP_200_OK,
    response_model=VideoListResponse,
    dependencies=[Depends(require_roles("ADMIN", "SAFETY_OFFICER", "VIEWER"))],
)
def list_videos(
    db: Annotated[Session, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> VideoListResponse:
    """List uploaded videos with their latest processing job summary."""
    total = db.execute(select(func.count()).select_from(Video)).scalar_one()
    videos = db.execute(
        select(Video)
        .order_by(Video.uploaded_at.desc(), Video.id.desc())
        .limit(limit)
        .offset(offset)
    ).scalars().all()

    items: list[VideoListItem] = []
    for video in videos:
        latest_job_row = db.execute(
            select(ProcessingJob)
            .where(ProcessingJob.video_id == video.id)
            .order_by(ProcessingJob.created_at.desc(), ProcessingJob.id.desc())
            .limit(1)
        ).scalar_one_or_none()

        latest_job = (
            LatestJobSummary(
                job_id=latest_job_row.id,
                status=latest_job_row.status,
                stage=latest_job_row.stage,
                progress_pct=latest_job_row.progress_pct,
                coverage_verified=latest_job_row.coverage_verified,
                updated_at=latest_job_row.updated_at,
            )
            if latest_job_row is not None
            else None
        )

        confirmed_incident_count = db.execute(
            select(func.count())
            .select_from(Incident)
            .where(
                Incident.video_id == video.id,
                Incident.confirmation_status == "CONFIRMED",
            )
        ).scalar_one()

        latest_score_row = db.execute(
            select(SafetyScore)
            .where(
                SafetyScore.video_id == video.id,
                SafetyScore.assessment_scope == "video",
            )
            .order_by(SafetyScore.created_at.desc(), SafetyScore.id.desc())
            .limit(1)
        ).scalar_one_or_none()

        items.append(
            VideoListItem(
                video_id=video.id,
                source_filename=video.source_filename,
                content_type=video.content_type,
                file_size_bytes=video.file_size_bytes,
                site_name=video.site_name,
                uploaded_at=video.uploaded_at,
                latest_job=latest_job,
                confirmed_incident_count=confirmed_incident_count,
                safety_score=(
                    SafetyScoreSummary(
                        score=latest_score_row.score,
                        status=latest_score_row.status,
                        score_version=latest_score_row.score_version,
                    )
                    if latest_score_row is not None
                    else None
                ),
            )
        )

    return VideoListResponse(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{video_id}",
    status_code=status.HTTP_200_OK,
    response_model=VideoDetailResponse,
    dependencies=[Depends(require_roles("ADMIN", "SAFETY_OFFICER", "VIEWER"))],
)
def get_video(
    video_id: UUID,
    db: Annotated[Session, Depends(get_db)],
) -> VideoDetailResponse:
    """Return stored video metadata and its latest processing job summary."""
    video = db.get(Video, video_id)
    if video is None:
        raise AppAPIError(
            status_code=404,
            code="VIDEO_NOT_FOUND",
            message=f"Video '{video_id}' was not found.",
            details={},
        )

    latest_job_row = db.execute(
        select(ProcessingJob)
        .where(ProcessingJob.video_id == video_id)
        .order_by(ProcessingJob.created_at.desc(), ProcessingJob.id.desc())
        .limit(1)
    ).scalar_one_or_none()

    latest_job = (
        LatestJobSummary(
            job_id=latest_job_row.id,
            status=latest_job_row.status,
            stage=latest_job_row.stage,
            progress_pct=latest_job_row.progress_pct,
            coverage_verified=latest_job_row.coverage_verified,
            updated_at=latest_job_row.updated_at,
        )
        if latest_job_row is not None
        else None
    )

    confirmed_incident_count = db.execute(
        select(func.count())
        .select_from(Incident)
        .where(
            Incident.video_id == video_id,
            Incident.confirmation_status == "CONFIRMED",
        )
    ).scalar_one()

    latest_score_row = db.execute(
        select(SafetyScore)
        .where(
            SafetyScore.video_id == video_id,
            SafetyScore.assessment_scope == "video",
        )
        .order_by(SafetyScore.created_at.desc(), SafetyScore.id.desc())
        .limit(1)
    ).scalar_one_or_none()

    risk_levels = db.execute(
        select(RiskAssessment.risk_level)
        .where(RiskAssessment.video_id == video_id)
        .order_by(RiskAssessment.created_at.desc(), RiskAssessment.id.desc())
    ).scalars().all()

    summary: ResultSummary | None = None
    if confirmed_incident_count > 0 or latest_score_row is not None or risk_levels:
        summary = ResultSummary(
            confirmed_incident_count=confirmed_incident_count,
            safety_score=(
                SafetyScoreSummary(
                    score=latest_score_row.score,
                    status=latest_score_row.status,
                    score_version=latest_score_row.score_version,
                )
                if latest_score_row is not None
                else None
            ),
            # Do not invent a rollup across multiple zone risk assessments.
            risk_status=risk_levels[0] if len(risk_levels) == 1 else None,
        )

    return VideoDetailResponse(
        video_id=video.id,
        source_filename=video.source_filename,
        content_type=video.content_type,
        file_size_bytes=video.file_size_bytes,
        bbox_format=video.bbox_format,
        duration_sec=video.duration_sec,
        frame_width=video.frame_width,
        frame_height=video.frame_height,
        fps=video.fps,
        frame_count=video.frame_count,
        site_name=video.site_name,
        uploaded_at=video.uploaded_at,
        latest_job=latest_job,
        summary=summary,
    )


@router.get(
    "/{video_id}/annotated",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_roles("ADMIN", "SAFETY_OFFICER", "VIEWER"))],
)
def get_annotated_video(
    video_id: UUID,
    db: Annotated[Session, Depends(get_db)],
    app_settings: Annotated[Settings, Depends(get_settings)],
):
    """Return a time-limited signed URL (Neon Object Storage) or stream local `annotated.mp4`."""
    from fastapi.responses import FileResponse, JSONResponse

    video = db.get(Video, video_id)
    if video is None:
        raise AppAPIError(
            status_code=404,
            code="VIDEO_NOT_FOUND",
            message=f"Video '{video_id}' was not found.",
            details={},
        )

    latest_job_row = db.execute(
        select(ProcessingJob)
        .where(
            ProcessingJob.video_id == video_id,
            ProcessingJob.status == "COMPLETED",
        )
        .order_by(ProcessingJob.created_at.desc(), ProcessingJob.id.desc())
        .limit(1)
    ).scalar_one_or_none()
    if latest_job_row is None:
        raise AppAPIError(
            status_code=404,
            code="ANNOTATED_VIDEO_NOT_FOUND",
            message="No completed processing job exists for this video.",
            details={},
        )

    if app_settings.storage_backend == "neon":
        storage = get_object_storage(app_settings)
        object_key = f"processed/jobs/{latest_job_row.id}/annotated.mp4"
        if not storage.object_exists(object_key):
            raise AppAPIError(
                status_code=404,
                code="ANNOTATED_VIDEO_NOT_FOUND",
                message="Annotated video artifact is not stored in object storage.",
                details={},
            )
        url = storage.presigned_get_url(
            object_key,
            expires_in=app_settings.storage_presigned_url_expires_sec,
        )
        return JSONResponse({"video_id": str(video_id), "job_id": str(latest_job_row.id), "url": url})

    job_root = app_settings.resolve_path(app_settings.worker_output_dir) / str(latest_job_row.id)
    candidates = sorted(job_root.glob("attempt_*/annotated.mp4")) if job_root.is_dir() else []
    if not candidates:
        raise AppAPIError(
            status_code=404,
            code="ANNOTATED_VIDEO_NOT_FOUND",
            message="Annotated video artifact was not found on local storage.",
            details={},
        )
    target = candidates[-1].resolve()
    try:
        target.relative_to(job_root.resolve())
    except ValueError as exc:
        raise AppAPIError(
            status_code=400,
            code="INVALID_VIDEO_PATH",
            message="Annotated video path validation failed.",
            details={},
        ) from exc

    return FileResponse(
        path=target,
        media_type="video/mp4",
        filename=f"annotated-{video_id.hex[:8]}.mp4",
    )
