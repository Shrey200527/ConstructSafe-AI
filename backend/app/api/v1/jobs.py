"""Processing job retrieval and worker result-ingestion API router (DRAFT contract).

[PROVISIONAL — AUTH REQUIRED BEFORE PRODUCTION/MERGE]
`POST /{job_id}/results` and `POST /{job_id}/status` are intended for the
internal analysis worker only. No authentication mechanism has been approved
yet; do not expose these routes publicly until the team agrees on one.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ...core.auth import require_roles, require_worker_token
from ...core.errors import AppAPIError
from ...db.base import utc_now
from ...db.models import Incident, ProcessingJob, RiskAssessment, SafetyScore, Zone
from ...db.session import get_db
from ...schemas.common import ResultSummary, SafetyScoreSummary
from ...schemas.jobs import JobDetailResponse, JobErrorDetail
from ...schemas.results import (
    JobResultsRequest,
    JobResultsResponse,
    JobStatusUpdateRequest,
)

router = APIRouter(prefix="/jobs", tags=["jobs"])

TERMINAL_JOB_STATUSES = {"COMPLETED", "FAILED", "CANCELLED"}

# [PROVISIONAL] Allowed worker-driven transitions. "COMPLETED" is excluded on
# purpose: completion is owned by POST /{job_id}/results so persisted results
# and job state commit in a single transaction.
_ALLOWED_STATUS_TRANSITIONS = {
    "QUEUED": {"QUEUED", "RUNNING", "FAILED", "CANCELLED"},
    "RUNNING": {"RUNNING", "FAILED", "CANCELLED"},
}


def _job_not_found(job_id: UUID) -> AppAPIError:
    return AppAPIError(
        status_code=404,
        code="JOB_NOT_FOUND",
        message=f"Processing job '{job_id}' was not found.",
        details={},
    )


def _invalid_job_state(job: ProcessingJob, action: str) -> AppAPIError:
    return AppAPIError(
        status_code=409,
        code="JOB_INVALID_STATE",
        message=f"Processing job '{job.id}' cannot accept {action} while status is '{job.status}'.",
        details={"job_id": str(job.id), "status": job.status},
    )


def _get_job_for_update(db: Session, job_id: UUID) -> ProcessingJob | None:
    """Fetch a job row with a write lock.

    `with_for_update()` emits `SELECT ... FOR UPDATE` on PostgreSQL, serializing
    concurrent /results and /status calls for the same job. SQLite silently
    ignores the clause, so tests cannot prove the Postgres locking behavior.
    """
    return db.execute(
        select(ProcessingJob)
        .where(ProcessingJob.id == job_id)
        .with_for_update()
    ).scalar_one_or_none()


def _split_duplicate_incidents(db: Session, video_id: UUID, incidents):
    """Partition payload incidents into (new_items, duplicate_count).

    An incident is a duplicate when its `event_key` already exists for the
    video in the DB or appeared earlier in the same payload. `event_key` is
    treated as opaque per the provisional contract.
    """
    keys = {item.event_key for item in incidents}
    existing_keys: set[str] = set()
    if keys:
        existing_keys = set(
            db.execute(
                select(Incident.event_key).where(
                    Incident.video_id == video_id,
                    Incident.event_key.in_(keys),
                )
            ).scalars().all()
        )

    new_items = []
    seen_keys: set[str] = set()
    duplicates = 0
    for item in incidents:
        if item.event_key in existing_keys or item.event_key in seen_keys:
            duplicates += 1
        else:
            seen_keys.add(item.event_key)
            new_items.append(item)
    return new_items, duplicates


@router.get(
    "/{job_id}",
    status_code=status.HTTP_200_OK,
    response_model=JobDetailResponse,
    dependencies=[Depends(require_roles("ADMIN", "SAFETY_OFFICER", "VIEWER"))],
)
def get_job(
    job_id: UUID,
    db: Annotated[Session, Depends(get_db)],
) -> JobDetailResponse:
    """Return stored status and metadata for a video processing job."""
    job = db.get(ProcessingJob, job_id)
    if job is None:
        raise _job_not_found(job_id)
    return _job_detail_response(db, job)


def _resolve_zone_pk(db: Session, zone_ref: str | None) -> UUID | None:
    """Resolve a Member 2 zone string to `zones.id`.

    Sentinel values like "ALL"/"UNASSIGNED" simply find no row and stay NULL;
    no fake zone records are created.
    """
    if zone_ref is None:
        return None
    zone = db.execute(
        select(Zone.id).where(Zone.zone_id == zone_ref)
    ).scalar_one_or_none()
    return zone


@router.post(
    "/{job_id}/results",
    status_code=status.HTTP_200_OK,
    response_model=JobResultsResponse,
    dependencies=[Depends(require_worker_token)],
)
def submit_job_results(
    job_id: UUID,
    payload: JobResultsRequest,
    db: Annotated[Session, Depends(get_db)],
) -> JobResultsResponse:
    """[PROVISIONAL — AUTH REQUIRED BEFORE PRODUCTION/MERGE]

    Persist finalized SafetyIntelligencePipeline results for a job and mark it
    COMPLETED in a single transaction.

    Idempotency: a repeated submission for an already-COMPLETED job performs
    no writes and returns HTTP 200 with `replayed=true`. [PROVISIONAL] Replay
    cannot verify payload equivalence — no request fingerprint is stored (the
    project has no migration strategy yet), so a divergent-but-valid payload is
    also accepted as a replay. Request validation, including coverage rules,
    still runs before the replay path.

    Concurrency: the job row is locked with SELECT ... FOR UPDATE (PostgreSQL)
    before the state check, serializing concurrent submissions for the same
    job. SQLite ignores the lock clause; Postgres behavior is untested here.
    """
    job = _get_job_for_update(db, job_id)
    if job is None:
        raise _job_not_found(job_id)

    result = payload.result
    video_id = job.video_id  # Canonical UUID from the job — never the payload string.

    # Up-front coverage consistency checks mirroring DB check constraints so
    # violations return 422 instead of an IntegrityError-driven 500. These run
    # before the replay path so invalid payloads are always rejected.
    score = result.safety_score
    if score.status == "CALCULATED" and not payload.coverage_verified:
        raise AppAPIError(
            status_code=422,
            code="VALIDATION_ERROR",
            message="safety_score.status 'CALCULATED' requires coverage_verified=true.",
            details={"field": "coverage_verified"},
        )
    for risk in result.risk_assessments:
        if risk.risk_level != "INSUFFICIENT_DATA" and not payload.coverage_verified:
            raise AppAPIError(
                status_code=422,
                code="VALIDATION_ERROR",
                message=(
                    "risk_assessments entries with a non-INSUFFICIENT_DATA "
                    "risk_level require coverage_verified=true."
                ),
                details={"field": "coverage_verified", "zone_id": risk.zone_id},
            )

    if job.status in TERMINAL_JOB_STATUSES:
        if job.status == "COMPLETED":
            # No writes on replay. `incidents_skipped_duplicates` keeps the same
            # meaning as the live path: payload incidents whose event_key already
            # exists for this video (or repeats within the payload).
            _, replay_duplicates = _split_duplicate_incidents(
                db, video_id, result.incidents
            )
            return JobResultsResponse(
                job_id=job.id,
                video_id=job.video_id,
                status=job.status,
                incidents_created=0,
                incidents_skipped_duplicates=replay_duplicates,
                replayed=True,
                completed_at=job.completed_at,
            )
        raise _invalid_job_state(job, "result submission")

    # Resolve zone strings once per distinct value.
    zone_refs = {
        item.zone_id for item in result.incidents if item.zone_id is not None
    } | {risk.zone_id for risk in result.risk_assessments}
    if score.assessment_scope == "zone" and score.scope_id is not None:
        zone_refs.add(score.scope_id)
    zone_pk_by_ref = {
        ref: _resolve_zone_pk(db, ref) for ref in zone_refs
    }

    incidents_created = 0
    new_incidents, incidents_skipped = _split_duplicate_incidents(
        db, video_id, result.incidents
    )
    try:
        for item in new_incidents:
            db.add(
                Incident(
                    source_incident_id=item.incident_id,
                    video_id=video_id,
                    job_id=job.id,
                    zone_pk=zone_pk_by_ref.get(item.zone_id),
                    zone_id=item.zone_id,
                    event_key=item.event_key,
                    event_type=item.event_type,
                    track_id=(
                        str(item.track_id) if item.track_id is not None else None
                    ),
                    start_timestamp_sec=item.start_timestamp_sec,
                    confirmed_timestamp_sec=item.confirmed_timestamp_sec,
                    duration_sec=item.duration_sec,
                    severity=item.severity,
                    confidence=item.confidence,
                    evidence_frame_index=item.evidence_frame_index,
                    explanation=item.explanation,
                    factors=item.factors,
                    # Engine eligibility gate: every ingested row comes from
                    # finalize(), i.e. temporally confirmed incidents only.
                    confirmation_status="CONFIRMED",
                    status=item.status,
                )
            )
            incidents_created += 1

        score_zone_pk = (
            zone_pk_by_ref.get(score.scope_id)
            if score.assessment_scope == "zone"
            else None
        )
        score_row = SafetyScore(
            video_id=video_id,
            zone_pk=score_zone_pk,
            job_id=job.id,
            assessment_scope=score.assessment_scope,
            scope_id=score.scope_id,
            score=score.score,
            status=score.status,
            coverage_verified=payload.coverage_verified,
            incident_count=score.incident_count,
            component_penalties=score.component_penalties,
            score_version=score.score_version,
            window_start_sec=payload.window_start_sec,
            window_end_sec=payload.window_end_sec,
            explanation=score.explanation,
        )
        db.add(score_row)
        db.flush()

        risk_ids: list[UUID] = []
        for risk in result.risk_assessments:
            risk_row = RiskAssessment(
                video_id=video_id,
                zone_pk=zone_pk_by_ref.get(risk.zone_id),
                job_id=job.id,
                zone_ref=risk.zone_id,
                risk_level=risk.risk_level,
                risk_score=risk.risk_score,
                incident_count=risk.incident_count,
                severity_weighted_count=risk.severity_weighted_count,
                contributors=risk.contributors,
                method=risk.method,
                coverage_verified=payload.coverage_verified,
                window_start_sec=payload.window_start_sec,
                window_end_sec=payload.window_end_sec,
            )
            db.add(risk_row)
            db.flush()
            risk_ids.append(risk_row.id)

        now = utc_now()
        job.status = "COMPLETED"
        job.completed_at = now
        job.coverage_verified = payload.coverage_verified
        job.frames_processed = payload.frames_processed
        if job.started_at is None:
            job.started_at = now
        if payload.model_name is not None:
            job.model_name = payload.model_name
        if payload.model_version is not None:
            job.model_version = payload.model_version
        if payload.pipeline_version is not None:
            job.pipeline_version = payload.pipeline_version

        db.commit()
    except IntegrityError as exc:
        # UNIQUE (video_id, event_key) conflict from a concurrent writer that
        # the pre-fetch could not see (e.g. another job processing the same
        # video). Return a clean 409 without leaking DB details.
        db.rollback()
        raise AppAPIError(
            status_code=409,
            code="DUPLICATE_RESULT",
            message=(
                "Result conflicts with already-persisted data "
                "(duplicate event_key for this video)."
            ),
            details={},
        ) from exc
    except Exception as exc:
        db.rollback()
        raise AppAPIError(
            status_code=500,
            code="INTERNAL_ERROR",
            message="Failed to persist processing results.",
            details={},
        ) from exc

    return JobResultsResponse(
        job_id=job.id,
        video_id=job.video_id,
        status=job.status,
        incidents_created=incidents_created,
        incidents_skipped_duplicates=incidents_skipped,
        safety_score_id=score_row.id,
        risk_assessment_ids=risk_ids,
        replayed=False,
        completed_at=job.completed_at,
    )


@router.post(
    "/{job_id}/status",
    status_code=status.HTTP_200_OK,
    response_model=JobDetailResponse,
    dependencies=[Depends(require_worker_token)],
)
def update_job_status(
    job_id: UUID,
    payload: JobStatusUpdateRequest,
    db: Annotated[Session, Depends(get_db)],
) -> JobDetailResponse:
    """[PROVISIONAL — AUTH REQUIRED BEFORE PRODUCTION/MERGE]

    Worker heartbeat: update job status/stage/progress/frames_processed.
    `COMPLETED` is rejected here — use POST /{job_id}/results instead.
    Repeating the current terminal status is treated as an idempotent no-op.
    `progress_pct` and `frames_processed` are monotonic: lower values than the
    stored ones are rejected with 409.
    """
    job = _get_job_for_update(db, job_id)
    if job is None:
        raise _job_not_found(job_id)

    new_status = payload.status
    if new_status == "COMPLETED":
        raise AppAPIError(
            status_code=409,
            code="JOB_INVALID_STATE",
            message=(
                "Job status 'COMPLETED' cannot be set via this endpoint; "
                "submit results via POST /api/v1/jobs/{job_id}/results instead."
            ),
            details={"job_id": str(job.id), "status": job.status},
        )

    if job.status in TERMINAL_JOB_STATUSES:
        is_replay = (
            (new_status is None or new_status == job.status)
            and payload.stage is None
            and payload.progress_pct is None
            and payload.frames_processed is None
        )
        if is_replay:
            # Idempotent no-op for terminal jobs (e.g. retried heartbeat).
            return _job_detail_response(db, job)
        raise _invalid_job_state(job, "status updates")

    if new_status is not None and new_status != job.status:
        allowed = _ALLOWED_STATUS_TRANSITIONS.get(job.status, set())
        if new_status not in allowed:
            raise _invalid_job_state(job, f"transition to '{new_status}'")
        job.status = new_status
        now = utc_now()
        if new_status == "RUNNING" and job.started_at is None:
            job.started_at = now
        if new_status in {"FAILED", "CANCELLED"}:
            job.completed_at = now

    # Monotonic guards: progress and frames processed must not regress.
    if (
        payload.progress_pct is not None
        and job.progress_pct is not None
        and payload.progress_pct < job.progress_pct
    ):
        raise AppAPIError(
            status_code=409,
            code="JOB_INVALID_STATE",
            message=(
                f"progress_pct cannot decrease from {job.progress_pct} "
                f"to {payload.progress_pct}."
            ),
            details={"field": "progress_pct", "current": job.progress_pct},
        )
    if (
        payload.frames_processed is not None
        and payload.frames_processed < job.frames_processed
    ):
        raise AppAPIError(
            status_code=409,
            code="JOB_INVALID_STATE",
            message=(
                f"frames_processed cannot decrease from {job.frames_processed} "
                f"to {payload.frames_processed}."
            ),
            details={"field": "frames_processed", "current": job.frames_processed},
        )

    if payload.stage is not None:
        job.stage = payload.stage
    if payload.progress_pct is not None:
        job.progress_pct = payload.progress_pct
    if payload.frames_processed is not None:
        job.frames_processed = payload.frames_processed

    try:
        db.commit()
    except Exception as exc:
        db.rollback()
        raise AppAPIError(
            status_code=500,
            code="INTERNAL_ERROR",
            message="Failed to update job status.",
            details={},
        ) from exc

    return _job_detail_response(db, job)


def _job_detail_response(db: Session, job: ProcessingJob) -> JobDetailResponse:
    """Build the same detail payload as GET /{job_id} for a mutated job."""
    error_detail: JobErrorDetail | None = None
    if job.error_code is not None or job.error_message is not None:
        error_detail = JobErrorDetail(code=job.error_code, message=job.error_message)

    confirmed_incident_count = db.execute(
        select(func.count())
        .select_from(Incident)
        .where(
            Incident.job_id == job.id,
            Incident.confirmation_status == "CONFIRMED",
        )
    ).scalar_one()

    latest_score_row = db.execute(
        select(SafetyScore)
        .where(
            SafetyScore.job_id == job.id,
            SafetyScore.assessment_scope == "video",
        )
        .order_by(SafetyScore.created_at.desc(), SafetyScore.id.desc())
        .limit(1)
    ).scalar_one_or_none()

    risk_levels = db.execute(
        select(RiskAssessment.risk_level)
        .where(RiskAssessment.job_id == job.id)
        .order_by(RiskAssessment.created_at.desc(), RiskAssessment.id.desc())
    ).scalars().all()

    result_summary: ResultSummary | None = None
    if (
        job.status == "COMPLETED"
        or confirmed_incident_count > 0
        or latest_score_row is not None
        or risk_levels
    ):
        result_summary = ResultSummary(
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
            risk_status=risk_levels[0] if len(risk_levels) == 1 else None,
        )

    return JobDetailResponse(
        job_id=job.id,
        video_id=job.video_id,
        status=job.status,
        stage=job.stage,
        progress_pct=job.progress_pct,
        frames_processed=job.frames_processed,
        coverage_verified=job.coverage_verified,
        error=error_detail,
        result_summary=result_summary,
        created_at=job.created_at,
        started_at=job.started_at,
        completed_at=job.completed_at,
        updated_at=job.updated_at,
    )
