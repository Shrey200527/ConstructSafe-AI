"""Reports API router (PDF & CSV generation from real persisted DB records).

RBAC:
- POST /api/v1/reports: ADMIN, SAFETY_OFFICER
- GET /api/v1/reports, /{report_id}, /{report_id}/download: ADMIN, SAFETY_OFFICER, VIEWER
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ...core.auth import DemoPrincipal, require_roles
from ...core.config import Settings, get_settings
from ...core.errors import AppAPIError
from ...db.base import utc_now
from ...db.models import Report, User
from ...db.session import get_db
from ...schemas.reports import (
    ReportFormat,
    ReportGenerateRequest,
    ReportListResponse,
    ReportResponse,
    ReportStatus,
    ReportType,
)
from ...services.object_storage import get_object_storage
from ...services.report_generator import (
    collect_report_data,
    generate_and_store_report,
    resolve_report_path,
)

router = APIRouter(prefix="/reports", tags=["reports"])

DEFAULT_REPORT_LIMIT = 20
MAX_REPORT_LIMIT = 100


def _to_report_response(report: Report, api_prefix: str) -> ReportResponse:
    download_url = (
        f"{api_prefix.rstrip('/')}/reports/{report.id}/download"
        if report.status == "COMPLETED" and report.storage_filename
        else None
    )
    return ReportResponse(
        report_id=report.id,
        report_type=report.report_type,
        output_format=report.output_format,
        title=report.title,
        status=report.status,
        filters=report.filters or {},
        content_type=report.content_type,
        file_size_bytes=report.file_size_bytes,
        record_count=report.record_count,
        coverage_status=report.coverage_status,
        error_message=report.error_message,
        download_url=download_url,
        generated_by_user_id=report.generated_by_user_id,
        created_at=report.created_at,
        completed_at=report.completed_at,
    )


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=ReportResponse,
)
def generate_report(
    payload: ReportGenerateRequest,
    db: Annotated[Session, Depends(get_db)],
    app_settings: Annotated[Settings, Depends(get_settings)],
    current_user: Annotated[User | DemoPrincipal, Depends(require_roles("ADMIN", "SAFETY_OFFICER"))],
) -> ReportResponse:
    """Generate a PDF or CSV report from real persisted records and store privately."""
    report_id = uuid4()
    storage_dir = app_settings.resolve_path(app_settings.report_storage_dir)
    actor_user_id = None if isinstance(current_user, DemoPrincipal) else current_user.id

    try:
        data = collect_report_data(db, payload)
        stored = generate_and_store_report(
            report_id=report_id,
            output_format=payload.output_format,
            data=data,
            storage_dir=storage_dir,
        )
        if app_settings.storage_backend == "neon":
            local_report = resolve_report_path(storage_dir, stored.storage_filename)
            get_object_storage(app_settings).put_file(
                local_report,
                f"processed/reports/{stored.storage_filename}",
                content_type=stored.content_type,
            )
            local_report.unlink(missing_ok=True)
        now = utc_now()
        report = Report(
            id=report_id,
            report_type=payload.report_type,
            output_format=payload.output_format,
            title=data.title,
            status="COMPLETED",
            filters=data.filters_applied,
            storage_filename=stored.storage_filename,
            content_type=stored.content_type,
            file_size_bytes=stored.file_size_bytes,
            record_count=data.record_count,
            coverage_status=data.coverage_status,
            generated_by_user_id=actor_user_id,
            created_at=now,
            completed_at=now,
        )
        db.add(report)
        db.commit()
        db.refresh(report)
    except AppAPIError:
        raise
    except Exception as exc:
        db.rollback()
        failed_report = Report(
            id=report_id,
            report_type=payload.report_type,
            output_format=payload.output_format,
            title=payload.title or payload.report_type,
            status="FAILED",
            filters={
                "date_from": payload.date_from.isoformat() if payload.date_from else None,
                "date_to": payload.date_to.isoformat() if payload.date_to else None,
                "site_name": payload.site_name,
                "zone_id": payload.zone_id,
                "severity": payload.severity,
                "video_id": str(payload.video_id) if payload.video_id else None,
            },
            record_count=0,
            coverage_status="NO_DATA",
            error_message="Report generation failed. Please retry or contact an administrator.",
            generated_by_user_id=actor_user_id,
            completed_at=utc_now(),
        )
        try:
            db.add(failed_report)
            db.commit()
        except SQLAlchemyError:
            db.rollback()
        raise AppAPIError(
            status_code=500,
            code="REPORT_GENERATION_FAILED",
            message="Failed to generate report.",
            details={"report_id": str(report_id)},
        ) from exc

    return _to_report_response(report, app_settings.api_v1_prefix)


@router.get(
    "",
    status_code=status.HTTP_200_OK,
    response_model=ReportListResponse,
    dependencies=[Depends(require_roles("ADMIN", "SAFETY_OFFICER", "VIEWER"))],
)
def list_reports(
    db: Annotated[Session, Depends(get_db)],
    app_settings: Annotated[Settings, Depends(get_settings)],
    report_type: Annotated[ReportType | None, Query()] = None,
    output_format: Annotated[ReportFormat | None, Query()] = None,
    status_filter: Annotated[ReportStatus | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=MAX_REPORT_LIMIT)] = DEFAULT_REPORT_LIMIT,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ReportListResponse:
    """Return paginated history of generated reports."""
    filters = []
    if report_type is not None:
        filters.append(Report.report_type == report_type)
    if output_format is not None:
        filters.append(Report.output_format == output_format)
    if status_filter is not None:
        filters.append(Report.status == status_filter)

    total = int(
        db.execute(select(func.count()).select_from(Report).where(*filters)).scalar_one()
    )
    rows = db.execute(
        select(Report)
        .where(*filters)
        .order_by(Report.created_at.desc(), Report.id.desc())
        .limit(limit)
        .offset(offset)
    ).scalars().all()

    return ReportListResponse(
        items=[_to_report_response(row, app_settings.api_v1_prefix) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{report_id}",
    status_code=status.HTTP_200_OK,
    response_model=ReportResponse,
    dependencies=[Depends(require_roles("ADMIN", "SAFETY_OFFICER", "VIEWER"))],
)
def get_report(
    report_id: UUID,
    db: Annotated[Session, Depends(get_db)],
    app_settings: Annotated[Settings, Depends(get_settings)],
) -> ReportResponse:
    """Return metadata for a single generated report."""
    report = db.get(Report, report_id)
    if report is None:
        raise AppAPIError(
            status_code=404,
            code="REPORT_NOT_FOUND",
            message=f"Report '{report_id}' was not found.",
            details={},
        )
    return _to_report_response(report, app_settings.api_v1_prefix)


@router.get(
    "/{report_id}/download",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_roles("ADMIN", "SAFETY_OFFICER", "VIEWER"))],
)
def download_report(
    report_id: UUID,
    db: Annotated[Session, Depends(get_db)],
    app_settings: Annotated[Settings, Depends(get_settings)],
) -> FileResponse:
    """Stream a completed report file with strict path-traversal protection."""
    report = db.get(Report, report_id)
    if report is None:
        raise AppAPIError(
            status_code=404,
            code="REPORT_NOT_FOUND",
            message=f"Report '{report_id}' was not found.",
            details={},
        )
    if report.status != "COMPLETED" or not report.storage_filename:
        raise AppAPIError(
            status_code=409,
            code="REPORT_NOT_READY",
            message=f"Report '{report_id}' is not available for download (status: {report.status}).",
            details={"status": report.status},
        )

    storage_dir = app_settings.resolve_path(app_settings.report_storage_dir)
    cleanup_dir = None
    if app_settings.storage_backend == "neon":
        import shutil
        import tempfile
        from pathlib import Path

        from starlette.background import BackgroundTask

        object_key = f"processed/reports/{report.storage_filename}"
        storage = get_object_storage(app_settings)
        if not storage.object_exists(object_key):
            raise AppAPIError(
                status_code=404,
                code="REPORT_FILE_MISSING",
                message=f"Stored file for report '{report_id}' could not be found in object storage.",
                details={},
            )
        tmp_dir = Path(tempfile.mkdtemp(prefix="constructsafe_rpt_"))
        try:
            file_path = storage.download_file(object_key, tmp_dir / Path(report.storage_filename).name)
        except Exception:
            shutil.rmtree(tmp_dir, ignore_errors=True)
            raise
        cleanup_dir = BackgroundTask(shutil.rmtree, tmp_dir, ignore_errors=True)
    else:
        try:
            file_path = resolve_report_path(storage_dir, report.storage_filename)
        except ValueError as exc:
            raise AppAPIError(
                status_code=400,
                code="INVALID_REPORT_PATH",
                message="Report file path validation failed.",
                details={},
            ) from exc

        if not file_path.is_file():
            raise AppAPIError(
                status_code=404,
                code="REPORT_FILE_MISSING",
                message=f"Stored file for report '{report_id}' could not be found.",
                details={},
            )

    ext = "pdf" if report.output_format == "PDF" else "csv"
    download_name = f"constructsafe-{report.report_type.lower()}-{report.id.hex[:8]}.{ext}"
    media_type = report.content_type or (
        "application/pdf" if ext == "pdf" else "text/csv; charset=utf-8"
    )
    return FileResponse(
        path=file_path,
        media_type=media_type,
        filename=download_name,
        background=cleanup_dir,
    )
