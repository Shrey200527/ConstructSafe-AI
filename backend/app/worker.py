"""Single-process background worker for ConstructSafe AI video processing.

Reuses the existing detection/tracking pipeline (`ai.src.pipeline.process_video`)
and rule-based safety intelligence workflow
(`ai.src.safety_intelligence.real_detection_workflow.process_detection_export`)
without modifying API contracts or holding DB locks during inference.

Start independently from FastAPI:
    cd backend
    python -m app.worker
"""

from __future__ import annotations

import json
import logging
import re
import signal
import sys
import threading
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from .core.config import REPO_ROOT, Settings, get_settings
from .db.base import utc_now
from .db.models import (
    Detection,
    ProcessingJob,
    Video,
    Zone,
)
from .db.session import get_session_factory
from .services.job_result_persistence import persist_finalized_results
from .services.object_storage import get_object_storage

logger = logging.getLogger("constructsafe.worker")

PIPELINE_VERSION = "si-v1"
PipelineRunner = Callable[[Path, Path, dict[str, Any]], dict[str, Path]]


def _ensure_repo_root_on_path() -> None:
    root_str = str(REPO_ROOT)
    if root_str not in sys.path:
        sys.path.insert(0, root_str)


def _default_pipeline_runner(
    video_path: Path,
    output_dir: Path,
    config: dict[str, Any],
) -> dict[str, Path]:
    """Lazy-import AI pipeline so worker tests run without torch/ultralytics."""
    _ensure_repo_root_on_path()
    from ai.src.pipeline import process_video

    return process_video(video_path, output_dir, config)


def _resolve_video_path(upload_dir: Path, storage_path: str) -> Path:
    """Resolve stored video path safely inside `upload_dir`."""
    resolved_dir = upload_dir.resolve()
    candidate = (resolved_dir / storage_path).resolve()
    try:
        candidate.relative_to(resolved_dir)
    except ValueError as exc:
        raise ValueError("Stored video path escapes upload directory.") from exc
    return candidate


def _load_active_ai_zones(db: Session) -> list[Any]:
    """Load active DB zones and convert to `ai.src.safety_intelligence.schemas.Zone`."""
    _ensure_repo_root_on_path()
    from ai.src.safety_intelligence.schemas import Zone as AIZone

    rows = db.execute(
        select(Zone)
        .where(Zone.is_active.is_(True))
        .order_by(Zone.created_at.asc(), Zone.id.asc())
    ).scalars().all()

    ai_zones = []
    for row in rows:
        ai_zones.append(
            AIZone(
                zone_id=row.zone_id,
                name=row.name,
                zone_type=row.zone_type,
                polygon=tuple((float(p[0]), float(p[1])) for p in row.polygon),
                criticality=row.criticality,
            )
        )
    return ai_zones


def claim_next_queued_job(session_factory: sessionmaker[Session]) -> UUID | None:
    """Atomically claim the oldest QUEUED job and release DB lock immediately.

    Uses `SELECT ... FOR UPDATE SKIP LOCKED` on PostgreSQL and a conditional
    `UPDATE ... WHERE status = 'QUEUED'` guard everywhere (safe on SQLite too).
    """
    with session_factory() as db:
        dialect = db.bind.dialect.name if db.bind is not None else ""
        stmt = (
            select(ProcessingJob.id)
            .where(ProcessingJob.status == "QUEUED")
            .order_by(ProcessingJob.created_at.asc(), ProcessingJob.id.asc())
            .limit(1)
        )
        if dialect == "postgresql":
            stmt = stmt.with_for_update(skip_locked=True)

        job_id = db.execute(stmt).scalar_one_or_none()
        if job_id is None:
            return None

        now = utc_now()
        result = db.execute(
            update(ProcessingJob)
            .where(ProcessingJob.id == job_id, ProcessingJob.status == "QUEUED")
            .values(
                status="RUNNING",
                stage="CLAIMED",
                started_at=now,
                progress_pct=0.0,
                updated_at=now,
            )
        )
        if result.rowcount != 1:
            db.rollback()
            return None

        db.commit()
        return job_id


def _update_job_stage(
    session_factory: sessionmaker[Session],
    job_id: UUID,
    *,
    stage: str,
    progress_pct: float | None = None,
) -> None:
    with session_factory() as db:
        job = db.get(ProcessingJob, job_id)
        if job is None or job.status != "RUNNING":
            return
        job.stage = stage
        if progress_pct is not None:
            job.progress_pct = progress_pct
        job.updated_at = utc_now()
        db.commit()


_ABSOLUTE_PATH_PATTERN = re.compile(
    r"(?:[A-Za-z]:\\[^\s'\"]+|\\\\[^\s'\"]+|/(?:[^\s/'\"]+/)+[^\s'\"]*)"
)


def _sanitize_error_message(exc: BaseException) -> str:
    """Return a short error string safe for API exposure.

    Keeps the exception type and message but strips absolute filesystem
    paths (POSIX and Windows) that could leak server layout. Full details
    remain in worker logs via ``logger.exception``.
    """
    raw = f"{type(exc).__name__}: {exc}".strip()
    return _ABSOLUTE_PATH_PATTERN.sub("<path>", raw)[:500]


def _mark_job_failed(
    session_factory: sessionmaker[Session],
    job_id: UUID,
    *,
    error_code: str,
    error_message: str,
) -> None:
    sanitized = _ABSOLUTE_PATH_PATTERN.sub(
        "<path>", (error_message or "Video processing failed.").strip()
    )[:500]
    with session_factory() as db:
        job = db.get(ProcessingJob, job_id)
        if job is None or job.status in {"COMPLETED", "FAILED", "CANCELLED"}:
            return
        now = utc_now()
        job.status = "FAILED"
        job.error_code = error_code[:64]
        job.error_message = sanitized
        job.completed_at = now
        job.updated_at = now
        db.commit()


def _persist_results_atomically(
    session_factory: sessionmaker[Session],
    *,
    job_id: UUID,
    video_id: UUID,
    export_payload: dict[str, Any],
    workflow_output: dict[str, Any],
) -> None:
    """Persist detections, incidents, score, risks, video metadata & complete job."""
    assessment = workflow_output["assessment"]
    video_meta = export_payload.get("video_metadata") or {}
    frames = export_payload.get("frames") or []
    model_meta = export_payload.get("model") or {}
        # Persist compact workflow diagnostics, not frame-level reports.
    analysis_metadata = {
        "tracking_available": workflow_output.get("tracking_available"),
        "behavior_analysis_status": workflow_output.get(
            "behavior_analysis_status"
        ),
        "coverage_details": workflow_output.get("coverage_details"),
        "ppe_observation_summary": workflow_output.get(
            "ppe_observation_summary"
        ),
        "limitations": workflow_output.get("limitations", []),
        "frame_count": workflow_output.get("frame_count"),
        "frame_width": workflow_output.get("frame_width"),
        "frame_height": workflow_output.get("frame_height"),
        "schema_version": workflow_output.get("schema_version"),
        "bbox_format": workflow_output.get("bbox_format"),
    }

    with session_factory() as db:
        job = db.get(ProcessingJob, job_id)
        video = db.get(Video, video_id)
        if job is None or video is None:
            raise RuntimeError("Job or video record disappeared before persistence.")
        if job.status != "RUNNING":
            return
        job.analysis_metadata = analysis_metadata

        # Update video metadata discovered by the CV pipeline.
        if video_meta.get("duration_sec") is not None:
            video.duration_sec = float(video_meta["duration_sec"])
        if video_meta.get("width") is not None:
            video.frame_width = int(video_meta["width"])
        if video_meta.get("height") is not None:
            video.frame_height = int(video_meta["height"])
        if video_meta.get("source_fps") is not None:
            video.fps = float(video_meta["source_fps"])
        if video_meta.get("decoded_frames") is not None:
            video.frame_count = int(video_meta["decoded_frames"])

        # Persist frame-level detections (distinct from confirmed incidents).
        for frame in frames:
            frame_index = int(frame["frame_index"])
            timestamp_sec = float(frame["timestamp_sec"])
            for det in frame.get("detections") or []:
                x1, y1, x2, y2 = (float(v) for v in det["bbox_xyxy"])
                if x2 <= x1 or y2 <= y1:
                    continue
                class_name = str(det["class_name"])
                db.add(
                    Detection(
                        video_id=video_id,
                        job_id=job_id,
                        frame_index=frame_index,
                        timestamp_sec=timestamp_sec,
                        class_raw=class_name,
                        class_normalized=class_name.lower(),
                        bbox_x1=x1,
                        bbox_y1=y1,
                        bbox_x2=x2,
                        bbox_y2=y2,
                        confidence=float(det["confidence"]),
                        track_id=(
                            str(det["track_id"])
                            if det.get("track_id") is not None
                            else None
                        ),
                        extra_metadata={"class_id": det.get("class_id")},
                    )
                )

        # Shared persistence: incidents (event_key dedup), safety score,
        # risk assessments and job completion — same service the
        # POST /jobs/{id}/results endpoint uses.
        # Coverage is determined independently per dimension by real_detection_workflow.evaluate_coverage.
        persist_finalized_results(
            db,
            job=job,
            incidents=assessment["incidents"],
            safety_score=assessment["safety_score"],
            risk_assessments=assessment["risk_assessments"],
            coverage_verified=bool(workflow_output.get("coverage_verified", False)),
            frames_processed=len(frames),
            model_name=model_meta.get("name"),
            model_version=model_meta.get("version"),
            pipeline_version=PIPELINE_VERSION,
            stage="COMPLETED",
            progress_pct=100.0,
        )

        db.commit()


def recover_stale_jobs(
    session_factory: sessionmaker[Session],
    *,
    timeout_sec: float,
    now: datetime | None = None,
) -> int:
    """Re-queue RUNNING jobs whose ``updated_at`` heartbeat is stale.

    A job is stale when it has been RUNNING with no ``updated_at`` refresh
    for longer than ``timeout_sec`` — the signature of a crashed worker,
    since a live worker heartbeats during inference. Recovery is a
    conditional ``UPDATE ... WHERE status='RUNNING' AND updated_at < cutoff``
    per job, so concurrent workers cannot double-recover the same job and a
    job re-claimed in the meantime is left untouched.

    Re-queued jobs restart from QUEUED; persistence is atomic per attempt,
    so a crashed attempt left no partial incidents/scores/detections.
    Returns the number of jobs recovered.
    """
    reference = now or utc_now()
    cutoff = reference - timedelta(seconds=max(0.0, timeout_sec))
    recovered = 0
    with session_factory() as db:
        stale_ids = db.execute(
            select(ProcessingJob.id).where(
                ProcessingJob.status == "RUNNING",
                ProcessingJob.updated_at < cutoff,
            )
        ).scalars().all()
        for job_id in stale_ids:
            result = db.execute(
                update(ProcessingJob)
                .where(
                    ProcessingJob.id == job_id,
                    ProcessingJob.status == "RUNNING",
                    ProcessingJob.updated_at < cutoff,
                )
                .values(
                    status="QUEUED",
                    stage="QUEUED",
                    progress_pct=0.0,
                    frames_processed=0,
                    started_at=None,
                    updated_at=utc_now(),
                )
            )
            if result.rowcount == 1:
                recovered += 1
                logger.warning(
                    "Recovered stale RUNNING job %s: no heartbeat for over %.0fs; "
                    "re-queued for reprocessing.",
                    job_id,
                    timeout_sec,
                )
        db.commit()
    return recovered


def _touch_job_heartbeat(
    session_factory: sessionmaker[Session], job_id: UUID
) -> None:
    """Refresh ``updated_at`` for a still-RUNNING job (best-effort)."""
    try:
        with session_factory() as db:
            db.execute(
                update(ProcessingJob)
                .where(
                    ProcessingJob.id == job_id,
                    ProcessingJob.status == "RUNNING",
                )
                .values(updated_at=utc_now())
            )
            db.commit()
    except Exception:  # heartbeat must never kill inference
        logger.debug("Job %s heartbeat update failed", job_id, exc_info=True)


def _run_with_heartbeat(
    runner: PipelineRunner,
    video_path: Path,
    output_dir: Path,
    config: dict[str, Any],
    *,
    session_factory: sessionmaker[Session],
    job_id: UUID,
    interval_sec: float,
) -> dict[str, Path]:
    """Run the pipeline while a daemon thread keeps the job heartbeat fresh."""
    stop = threading.Event()

    def _beat() -> None:
        while not stop.wait(max(1.0, interval_sec)):
            _touch_job_heartbeat(session_factory, job_id)

    thread = threading.Thread(target=_beat, name=f"job-heartbeat-{job_id}", daemon=True)
    thread.start()
    try:
        return runner(video_path, output_dir, config)
    finally:
        stop.set()
        thread.join(timeout=5.0)


def process_claimed_job(
    job_id: UUID,
    *,
    session_factory: sessionmaker[Session],
    app_settings: Settings,
    pipeline_runner: PipelineRunner | None = None,
) -> bool:
    """Execute one already-claimed RUNNING job end to end without holding DB locks."""
    runner = pipeline_runner or _default_pipeline_runner

    with session_factory() as db:
        job = db.get(ProcessingJob, job_id)
        if job is None:
            return False
        video = db.get(Video, job.video_id)
        if video is None:
            _mark_job_failed(
                session_factory,
                job_id,
                error_code="VIDEO_NOT_FOUND",
                error_message="Associated video metadata record was not found.",
            )
            return False
        video_id = video.id
        storage_path = video.storage_path
        active_zones = _load_active_ai_zones(db)

    temp_input_path: Path | None = None
    if app_settings.storage_backend == "neon":
        import tempfile

        storage = get_object_storage(app_settings)
        object_key = f"raw/uploads/{storage_path}"
        if not storage.object_exists(object_key):
            _mark_job_failed(
                session_factory,
                job_id,
                error_code="VIDEO_FILE_MISSING",
                error_message="Uploaded video file was not found in object storage.",
            )
            return False
        tmp_dir = Path(tempfile.mkdtemp(prefix=f"cs_worker_{job_id.hex[:8]}_"))
        temp_input_path = tmp_dir / Path(storage_path).name
        try:
            storage.download_file(object_key, temp_input_path)
        except Exception as exc:
            _mark_job_failed(
                session_factory,
                job_id,
                error_code="VIDEO_DOWNLOAD_FAILED",
                error_message=_sanitize_error_message(exc),
            )
            return False
        video_path = temp_input_path
    else:
        upload_dir = app_settings.resolve_path(app_settings.video_upload_dir)
        try:
            video_path = _resolve_video_path(upload_dir, storage_path)
        except ValueError as exc:
            _mark_job_failed(
                session_factory,
                job_id,
                error_code="INVALID_VIDEO_PATH",
                error_message=str(exc),
            )
            return False

        if not video_path.is_file():
            _mark_job_failed(
                session_factory,
                job_id,
                error_code="VIDEO_FILE_MISSING",
                error_message="Uploaded video file was not found in server storage.",
            )
            return False

    if app_settings.ai_model_weights is None:
        _mark_job_failed(
            session_factory,
            job_id,
            error_code="MODEL_WEIGHTS_NOT_CONFIGURED",
            error_message="AI_MODEL_WEIGHTS is not configured for the worker.",
        )
        return False

    weights_path = app_settings.resolve_path(app_settings.ai_model_weights)
    if not weights_path.is_file():
        _mark_job_failed(
            session_factory,
            job_id,
            error_code="MODEL_WEIGHTS_FILE_MISSING",
            error_message=f"Configured AI model weights file was not found: {weights_path}",
        )
        return False

    # Each processing attempt gets a fresh directory. This prevents stale
    # outputs from a previous failed attempt from blocking a retry.
    attempt_id = uuid4().hex
    output_dir = (
        app_settings.resolve_path(app_settings.worker_output_dir)
        / str(job_id)
        / f"attempt_{attempt_id}"
    )

    try:
        _update_job_stage(session_factory, job_id, stage="DETECTING", progress_pct=15.0)
        pipeline_config: dict[str, Any] = {
            "weights": str(weights_path),
            "video_id": str(video_id),
            "frame_stride": app_settings.ai_frame_stride,
            "confidence": app_settings.ai_confidence,
            "image_size": app_settings.ai_image_size,
            "device": app_settings.ai_device or None,
        }
        outputs = _run_with_heartbeat(
            runner,
            video_path,
            output_dir,
            pipeline_config,
            session_factory=session_factory,
            job_id=job_id,
            interval_sec=app_settings.worker_heartbeat_interval_sec,
        )
        detections_path = Path(outputs["detections.json"])
        export_payload = json.loads(detections_path.read_text(encoding="utf-8"))

        _update_job_stage(
            session_factory,
            job_id,
            stage="SAFETY_ANALYSIS",
            progress_pct=75.0,
        )
        _ensure_repo_root_on_path()
        from ai.src.safety_intelligence.real_detection_workflow import (
            process_detection_export,
        )

        video_meta = export_payload.get("video_metadata") or {}
        frame_width = int(video_meta["width"])
        frame_height = int(video_meta["height"])
        # Adapt Member 1 `detections.json` schema (`class_name`, no top-level
        # `source_video`/`bbox_format`) to Member 2 `load_detection_export()`.
        adapted_frames = []
        for frame in export_payload.get("frames") or []:
            adapted_dets = []
            for det in frame.get("detections") or []:
                d = dict(det)
                if "class" not in d and "class_name" in d:
                    d["class"] = d["class_name"]
                adapted_dets.append(d)
            adapted_frames.append({**frame, "detections": adapted_dets})

        adapted_export = {
            **export_payload,
            "source_video": export_payload.get("source_video") or video_path.name,
            "bbox_format": export_payload.get("bbox_format") or "xyxy_pixels",
            "frames": adapted_frames,
        }
        workflow_output = process_detection_export(
            adapted_export,
            frame_width=frame_width,
            frame_height=frame_height,
            zones=active_zones,
        )

        _update_job_stage(
            session_factory,
            job_id,
            stage="PERSISTING",
            progress_pct=90.0,
        )
        if app_settings.storage_backend == "neon":
            storage = get_object_storage(app_settings)
            storage.put_file(
                detections_path,
                f"processed/jobs/{job_id}/detections.json",
                content_type="application/json",
            )
            annotated_out = outputs.get("annotated.mp4")
            if annotated_out is not None and Path(annotated_out).is_file():
                storage.put_file(
                    Path(annotated_out),
                    f"processed/jobs/{job_id}/annotated.mp4",
                    content_type="video/mp4",
                )

        _persist_results_atomically(
            session_factory,
            job_id=job_id,
            video_id=video_id,
            export_payload=export_payload,
            workflow_output=workflow_output,
        )
        return True
    except Exception as exc:
        logger.exception("Processing job %s failed", job_id)
        _mark_job_failed(
            session_factory,
            job_id,
            error_code="PIPELINE_FAILED",
            error_message=_sanitize_error_message(exc),
        )
        return False
    finally:
        if temp_input_path is not None:
            import shutil

            shutil.rmtree(temp_input_path.parent, ignore_errors=True)


def run_once(
    *,
    session_factory: sessionmaker[Session] | None = None,
    app_settings: Settings | None = None,
    pipeline_runner: PipelineRunner | None = None,
) -> bool:
    """Claim and process at most one queued job. Returns True if a job was claimed."""
    settings = app_settings or get_settings()
    factory = session_factory or get_session_factory()
    recover_stale_jobs(
        factory, timeout_sec=settings.worker_stale_job_timeout_sec
    )
    job_id = claim_next_queued_job(factory)
    if job_id is None:
        return False
    process_claimed_job(
        job_id,
        session_factory=factory,
        app_settings=settings,
        pipeline_runner=pipeline_runner,
    )
    return True


def run_worker_loop(
    *,
    stop_event: threading.Event | None = None,
    app_settings: Settings | None = None,
) -> None:
    """Continuously poll for QUEUED jobs until stop_event is set."""
    settings = app_settings or get_settings()
    stopper = stop_event or threading.Event()
    poll_interval = max(0.25, float(settings.worker_poll_interval_sec))

    logger.info("ConstructSafe AI worker started (poll interval %.2fs).", poll_interval)
    while not stopper.is_set():
        processed = run_once(app_settings=settings)
        if not processed:
            stopper.wait(poll_interval)
    logger.info("ConstructSafe AI worker stopped.")


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    stop_event = threading.Event()

    def _handle_signal(_signum: int, _frame: Any) -> None:
        logger.info("Shutdown signal received; finishing current job if any.")
        stop_event.set()

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    run_worker_loop(stop_event=stop_event)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
