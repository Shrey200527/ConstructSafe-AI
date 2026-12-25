"""Safety Analytics API router (protected by fail-closed admin authorization).

All analytics use real persisted database records only:
- Confirmed incidents only (`confirmation_status == 'CONFIRMED'`).
- Raw frame detections are NEVER counted as incidents.
- Insufficient-coverage safety scores and INSUFFICIENT_DATA risk rows are
  preserved as NULL / withheld and excluded from numerical averages.
- PPE compliance percentages are NOT calculated without a worker denominator.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...core.auth import require_roles
from ...core.errors import AppAPIError
from ...db.models import (
    Incident,
    ProcessingJob,
    RiskAssessment,
    SafetyScore,
    Video,
    Zone,
)
from ...db.session import get_db
from ...schemas.analytics import (
    AnalyticsCoverageResponse,
    AnalyticsSummaryResponse,
    AnalyticsTrendsResponse,
    EventTypeBreakdownResponse,
    TimeBucket,
    TrendPoint,
    ZoneRiskItem,
    ZoneRiskResponse,
)

router = APIRouter(
    prefix="/analytics",
    tags=["analytics"],
    dependencies=[Depends(require_roles("ADMIN", "SAFETY_OFFICER", "VIEWER"))],
)

SENTINEL_ZONE_REFS = frozenset({"ALL", "UNASSIGNED"})
DEFAULT_LIMIT = 20
MAX_LIMIT = 100


def _validate_date_bounds(
    date_from: date | None,
    date_to: date | None,
) -> tuple[datetime | None, datetime | None]:
    if date_from is not None and date_to is not None and date_to < date_from:
        raise AppAPIError(
            status_code=422,
            code="VALIDATION_ERROR",
            message="date_to cannot precede date_from.",
            details={"date_from": date_from.isoformat(), "date_to": date_to.isoformat()},
        )
    start_dt = (
        datetime.combine(date_from, time.min, tzinfo=timezone.utc)
        if date_from is not None
        else None
    )
    end_dt = (
        datetime.combine(date_to + timedelta(days=1), time.min, tzinfo=timezone.utc)
        if date_to is not None
        else None
    )
    return start_dt, end_dt


def _bucket_key(timestamp: datetime, bucket: TimeBucket) -> str:
    utc_dt = timestamp if timestamp.tzinfo is not None else timestamp.replace(tzinfo=timezone.utc)
    utc_dt = utc_dt.astimezone(timezone.utc)
    if bucket == "day":
        return utc_dt.strftime("%Y-%m-%d")
    if bucket == "week":
        iso_year, iso_week, _ = utc_dt.isocalendar()
        return f"{iso_year}-W{iso_week:02d}"
    return utc_dt.strftime("%Y-%m")


def _incident_filters(
    *,
    start_dt: datetime | None,
    end_dt: datetime | None,
    video_id: UUID | None,
    zone_id: str | None,
    site_name: str | None,
) -> tuple[list, bool]:
    filters = [Incident.confirmation_status == "CONFIRMED"]
    needs_video_join = False
    if start_dt is not None:
        filters.append(Incident.created_at >= start_dt)
    if end_dt is not None:
        filters.append(Incident.created_at < end_dt)
    if video_id is not None:
        filters.append(Incident.video_id == video_id)
    if zone_id is not None and zone_id.strip():
        filters.append(Incident.zone_id == zone_id.strip())
    if site_name is not None and site_name.strip():
        needs_video_join = True
        filters.append(Video.site_name == site_name.strip())
    return filters, needs_video_join


def _score_filters(
    *,
    start_dt: datetime | None,
    end_dt: datetime | None,
    video_id: UUID | None,
    zone_id: str | None,
    site_name: str | None,
) -> tuple[list, bool]:
    filters = []
    needs_video_join = False
    if start_dt is not None:
        filters.append(SafetyScore.created_at >= start_dt)
    if end_dt is not None:
        filters.append(SafetyScore.created_at < end_dt)
    if video_id is not None:
        filters.append(SafetyScore.video_id == video_id)
    if zone_id is not None and zone_id.strip():
        filters.append(SafetyScore.scope_id == zone_id.strip())
    if site_name is not None and site_name.strip():
        needs_video_join = True
        filters.append(Video.site_name == site_name.strip())
    return filters, needs_video_join


def _risk_filters(
    *,
    start_dt: datetime | None,
    end_dt: datetime | None,
    video_id: UUID | None,
    zone_id: str | None,
    site_name: str | None,
) -> tuple[list, bool]:
    filters = []
    needs_video_join = False
    if start_dt is not None:
        filters.append(RiskAssessment.created_at >= start_dt)
    if end_dt is not None:
        filters.append(RiskAssessment.created_at < end_dt)
    if video_id is not None:
        filters.append(RiskAssessment.video_id == video_id)
    if zone_id is not None and zone_id.strip():
        filters.append(RiskAssessment.zone_ref == zone_id.strip())
    if site_name is not None and site_name.strip():
        needs_video_join = True
        filters.append(Video.site_name == site_name.strip())
    return filters, needs_video_join


@router.get(
    "/summary",
    status_code=status.HTTP_200_OK,
    response_model=AnalyticsSummaryResponse,
)
def get_analytics_summary(
    db: Annotated[Session, Depends(get_db)],
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
    site_name: Annotated[str | None, Query(min_length=1, max_length=150)] = None,
    video_id: Annotated[UUID | None, Query()] = None,
    zone_id: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
) -> AnalyticsSummaryResponse:
    """Return confirmed-incident summary, severity/event counts, and verified scores."""
    start_dt, end_dt = _validate_date_bounds(date_from, date_to)

    inc_filters, inc_join = _incident_filters(
        start_dt=start_dt, end_dt=end_dt, video_id=video_id, zone_id=zone_id, site_name=site_name
    )
    inc_base = select(func.count()).select_from(Incident)
    sev_stmt = select(Incident.severity, func.count()).group_by(Incident.severity)
    evt_stmt = select(Incident.event_type, func.count()).group_by(Incident.event_type)
    if inc_join:
        inc_base = inc_base.join(Video, Incident.video_id == Video.id)
        sev_stmt = sev_stmt.join(Video, Incident.video_id == Video.id)
        evt_stmt = evt_stmt.join(Video, Incident.video_id == Video.id)

    total_incidents = db.execute(inc_base.where(*inc_filters)).scalar_one()
    severity_counts = {
        row[0]: int(row[1]) for row in db.execute(sev_stmt.where(*inc_filters)).all()
    }
    event_type_counts = {
        row[0]: int(row[1]) for row in db.execute(evt_stmt.where(*inc_filters)).all()
    }

    score_filters, score_join = _score_filters(
        start_dt=start_dt, end_dt=end_dt, video_id=video_id, zone_id=zone_id, site_name=site_name
    )
    score_count_stmt = select(func.count()).select_from(SafetyScore)
    latest_score_stmt = select(SafetyScore).order_by(
        SafetyScore.created_at.desc(), SafetyScore.id.desc()
    ).limit(1)
    avg_score_stmt = select(func.avg(SafetyScore.score)).where(
        SafetyScore.status == "CALCULATED",
        SafetyScore.coverage_verified.is_(True),
        SafetyScore.score.is_not(None),
    )
    if score_join:
        score_count_stmt = score_count_stmt.join(Video, SafetyScore.video_id == Video.id)
        latest_score_stmt = latest_score_stmt.join(Video, SafetyScore.video_id == Video.id)
        avg_score_stmt = avg_score_stmt.join(Video, SafetyScore.video_id == Video.id)

    score_count = db.execute(score_count_stmt.where(*score_filters)).scalar_one()
    latest_score_row = db.execute(latest_score_stmt.where(*score_filters)).scalar_one_or_none()
    avg_verified = db.execute(avg_score_stmt.where(*score_filters)).scalar_one()

    if latest_score_row is None:
        coverage_status = "NO_DATA"
        latest_score_value = None
    elif latest_score_row.status == "CALCULATED" and latest_score_row.score is not None:
        coverage_status = "CALCULATED"
        latest_score_value = round(float(latest_score_row.score), 2)
    else:
        coverage_status = "INSUFFICIENT_COVERAGE"
        latest_score_value = None

    risk_filters, risk_join = _risk_filters(
        start_dt=start_dt, end_dt=end_dt, video_id=video_id, zone_id=zone_id, site_name=site_name
    )
    risk_count_stmt = select(func.count()).select_from(RiskAssessment)
    high_risk_stmt = (
        select(func.count(func.distinct(RiskAssessment.zone_ref)))
        .select_from(RiskAssessment)
        .where(
            RiskAssessment.risk_level == "HIGH",
            RiskAssessment.coverage_verified.is_(True),
            RiskAssessment.zone_ref.notin_(SENTINEL_ZONE_REFS),
        )
    )
    if risk_join:
        risk_count_stmt = risk_count_stmt.join(Video, RiskAssessment.video_id == Video.id)
        high_risk_stmt = high_risk_stmt.join(Video, RiskAssessment.video_id == Video.id)

    risk_count = db.execute(risk_count_stmt.where(*risk_filters)).scalar_one()
    high_risk_zones = db.execute(high_risk_stmt.where(*risk_filters)).scalar_one()

    return AnalyticsSummaryResponse(
        confirmed_incident_count=int(total_incidents),
        severity_counts=severity_counts,
        event_type_counts=event_type_counts,
        latest_safety_score=latest_score_value,
        average_verified_safety_score=(
            round(float(avg_verified), 2) if avg_verified is not None else None
        ),
        coverage_status=coverage_status,
        high_risk_zone_count=int(high_risk_zones),
        assessment_count=int(score_count) + int(risk_count),
        ppe_compliance_available=False,
    )


@router.get(
    "/trends",
    status_code=status.HTTP_200_OK,
    response_model=AnalyticsTrendsResponse,
)
def get_analytics_trends(
    db: Annotated[Session, Depends(get_db)],
    bucket: Annotated[TimeBucket, Query()] = "day",
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
    site_name: Annotated[str | None, Query(min_length=1, max_length=150)] = None,
    video_id: Annotated[UUID | None, Query()] = None,
    zone_id: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
) -> AnalyticsTrendsResponse:
    """Return UTC bucketed incident counts and coverage-verified safety score averages."""
    start_dt, end_dt = _validate_date_bounds(date_from, date_to)

    inc_filters, inc_join = _incident_filters(
        start_dt=start_dt, end_dt=end_dt, video_id=video_id, zone_id=zone_id, site_name=site_name
    )
    inc_stmt = select(Incident.created_at)
    if inc_join:
        inc_stmt = inc_stmt.join(Video, Incident.video_id == Video.id)
    inc_counts: dict[str, int] = defaultdict(int)
    for ts in db.execute(inc_stmt.where(*inc_filters)).scalars().all():
        inc_counts[_bucket_key(ts, bucket)] += 1

    incident_series = [
        TrendPoint(bucket=key, value=float(count), count=count)
        for key, count in sorted(inc_counts.items())
    ]

    score_filters, score_join = _score_filters(
        start_dt=start_dt, end_dt=end_dt, video_id=video_id, zone_id=zone_id, site_name=site_name
    )
    score_stmt = select(SafetyScore.created_at, SafetyScore.score).where(
        SafetyScore.status == "CALCULATED",
        SafetyScore.coverage_verified.is_(True),
        SafetyScore.score.is_not(None),
    )
    if score_join:
        score_stmt = score_stmt.join(Video, SafetyScore.video_id == Video.id)

    score_buckets: dict[str, list[float]] = defaultdict(list)
    for ts, score in db.execute(score_stmt.where(*score_filters)).all():
        score_buckets[_bucket_key(ts, bucket)].append(float(score))

    safety_score_series = [
        TrendPoint(
            bucket=key,
            value=round(sum(vals) / len(vals), 2),
            count=len(vals),
        )
        for key, vals in sorted(score_buckets.items())
    ]

    return AnalyticsTrendsResponse(
        bucket=bucket,
        incident_series=incident_series,
        safety_score_series=safety_score_series,
    )


@router.get(
    "/event-types",
    status_code=status.HTTP_200_OK,
    response_model=EventTypeBreakdownResponse,
)
def get_event_type_breakdown(
    db: Annotated[Session, Depends(get_db)],
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
    site_name: Annotated[str | None, Query(min_length=1, max_length=150)] = None,
    video_id: Annotated[UUID | None, Query()] = None,
    zone_id: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
) -> EventTypeBreakdownResponse:
    """Return confirmed incidents grouped by event_type."""
    start_dt, end_dt = _validate_date_bounds(date_from, date_to)
    inc_filters, inc_join = _incident_filters(
        start_dt=start_dt, end_dt=end_dt, video_id=video_id, zone_id=zone_id, site_name=site_name
    )
    stmt = select(Incident.event_type, func.count()).group_by(Incident.event_type)
    if inc_join:
        stmt = stmt.join(Video, Incident.video_id == Video.id)

    counts = {row[0]: int(row[1]) for row in db.execute(stmt.where(*inc_filters)).all()}
    return EventTypeBreakdownResponse(
        total_confirmed_incidents=sum(counts.values()),
        event_type_counts=counts,
        ppe_compliance_available=False,
    )


@router.get(
    "/zone-risk",
    status_code=status.HTTP_200_OK,
    response_model=ZoneRiskResponse,
)
def get_zone_risk_performance(
    db: Annotated[Session, Depends(get_db)],
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
    site_name: Annotated[str | None, Query(min_length=1, max_length=150)] = None,
    video_id: Annotated[UUID | None, Query()] = None,
    zone_id: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ZoneRiskResponse:
    """Return paginated zone-level confirmed incident counts, risk, and safety scores."""
    start_dt, end_dt = _validate_date_bounds(date_from, date_to)

    zones_by_ref = {
        z.zone_id: z.name for z in db.execute(select(Zone.zone_id, Zone.name)).all()
    }

    inc_filters, inc_join = _incident_filters(
        start_dt=start_dt, end_dt=end_dt, video_id=video_id, zone_id=zone_id, site_name=site_name
    )
    inc_stmt = select(Incident.zone_id, func.count()).group_by(Incident.zone_id)
    if inc_join:
        inc_stmt = inc_stmt.join(Video, Incident.video_id == Video.id)
    inc_by_zone: dict[str, int] = {
        (row[0] or "UNASSIGNED"): int(row[1])
        for row in db.execute(inc_stmt.where(*inc_filters)).all()
    }

    risk_filters, risk_join = _risk_filters(
        start_dt=start_dt, end_dt=end_dt, video_id=video_id, zone_id=zone_id, site_name=site_name
    )
    risk_stmt = select(RiskAssessment).order_by(
        RiskAssessment.created_at.desc(), RiskAssessment.id.desc()
    )
    if risk_join:
        risk_stmt = risk_stmt.join(Video, RiskAssessment.video_id == Video.id)
    latest_risk_by_zone: dict[str, RiskAssessment] = {}
    for risk in db.execute(risk_stmt.where(*risk_filters)).scalars().all():
        latest_risk_by_zone.setdefault(risk.zone_ref, risk)

    score_filters, score_join = _score_filters(
        start_dt=start_dt, end_dt=end_dt, video_id=video_id, zone_id=zone_id, site_name=site_name
    )
    score_stmt = (
        select(SafetyScore)
        .where(SafetyScore.assessment_scope == "zone", SafetyScore.scope_id.is_not(None))
        .order_by(SafetyScore.created_at.desc(), SafetyScore.id.desc())
    )
    if score_join:
        score_stmt = score_stmt.join(Video, SafetyScore.video_id == Video.id)
    latest_score_by_zone: dict[str, SafetyScore] = {}
    for sc in db.execute(score_stmt.where(*score_filters)).scalars().all():
        latest_score_by_zone.setdefault(sc.scope_id, sc)

    all_refs = sorted(
        set(inc_by_zone.keys()) | set(latest_risk_by_zone.keys()) | set(latest_score_by_zone.keys())
    )
    page_refs = all_refs[offset : offset + limit]
    items = []
    for ref in page_refs:
        risk_row = latest_risk_by_zone.get(ref)
        score_row = latest_score_by_zone.get(ref)
        items.append(
            ZoneRiskItem(
                zone_id=ref,
                name=zones_by_ref.get(ref),
                incident_count=inc_by_zone.get(ref, 0),
                safety_score=(
                    round(float(score_row.score), 2)
                    if score_row is not None
                    and score_row.status == "CALCULATED"
                    and score_row.score is not None
                    else None
                ),
                safety_score_status=score_row.status if score_row is not None else None,
                risk_level=risk_row.risk_level if risk_row is not None else None,
                risk_score=(
                    round(float(risk_row.risk_score), 2)
                    if risk_row is not None
                    and risk_row.risk_level != "INSUFFICIENT_DATA"
                    and risk_row.risk_score is not None
                    else None
                ),
                coverage_verified=(
                    risk_row.coverage_verified
                    if risk_row is not None
                    else (score_row.coverage_verified if score_row is not None else None)
                ),
            )
        )

    return ZoneRiskResponse(
        items=items,
        total=len(all_refs),
        limit=limit,
        offset=offset,
    )


@router.get(
    "/coverage",
    status_code=status.HTTP_200_OK,
    response_model=AnalyticsCoverageResponse,
)
def get_analytics_coverage(
    db: Annotated[Session, Depends(get_db)],
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
    site_name: Annotated[str | None, Query(min_length=1, max_length=150)] = None,
    video_id: Annotated[UUID | None, Query()] = None,
) -> AnalyticsCoverageResponse:
    """Return explicit coverage verification counts for jobs, scores, and risk rows."""
    start_dt, end_dt = _validate_date_bounds(date_from, date_to)

    job_filters = []
    job_join = False
    if start_dt is not None:
        job_filters.append(ProcessingJob.created_at >= start_dt)
    if end_dt is not None:
        job_filters.append(ProcessingJob.created_at < end_dt)
    if video_id is not None:
        job_filters.append(ProcessingJob.video_id == video_id)
    if site_name is not None and site_name.strip():
        job_join = True
        job_filters.append(Video.site_name == site_name.strip())

    total_jobs_stmt = select(func.count()).select_from(ProcessingJob)
    completed_jobs_stmt = select(func.count()).select_from(ProcessingJob).where(
        ProcessingJob.status == "COMPLETED"
    )
    if job_join:
        total_jobs_stmt = total_jobs_stmt.join(Video, ProcessingJob.video_id == Video.id)
        completed_jobs_stmt = completed_jobs_stmt.join(Video, ProcessingJob.video_id == Video.id)

    total_jobs = int(db.execute(total_jobs_stmt.where(*job_filters)).scalar_one())
    completed_jobs = int(db.execute(completed_jobs_stmt.where(*job_filters)).scalar_one())

    score_filters, score_join = _score_filters(
        start_dt=start_dt, end_dt=end_dt, video_id=video_id, zone_id=None, site_name=site_name
    )
    sc_ver_stmt = select(func.count()).select_from(SafetyScore).where(
        SafetyScore.status == "CALCULATED", SafetyScore.coverage_verified.is_(True)
    )
    sc_ins_stmt = select(func.count()).select_from(SafetyScore).where(
        SafetyScore.status == "INSUFFICIENT_COVERAGE"
    )
    if score_join:
        sc_ver_stmt = sc_ver_stmt.join(Video, SafetyScore.video_id == Video.id)
        sc_ins_stmt = sc_ins_stmt.join(Video, SafetyScore.video_id == Video.id)
    verified_scores = int(db.execute(sc_ver_stmt.where(*score_filters)).scalar_one())
    insuff_scores = int(db.execute(sc_ins_stmt.where(*score_filters)).scalar_one())

    risk_filters, risk_join = _risk_filters(
        start_dt=start_dt, end_dt=end_dt, video_id=video_id, zone_id=None, site_name=site_name
    )
    rk_ver_stmt = select(func.count()).select_from(RiskAssessment).where(
        RiskAssessment.risk_level != "INSUFFICIENT_DATA", RiskAssessment.coverage_verified.is_(True)
    )
    rk_ins_stmt = select(func.count()).select_from(RiskAssessment).where(
        RiskAssessment.risk_level == "INSUFFICIENT_DATA"
    )
    if risk_join:
        rk_ver_stmt = rk_ver_stmt.join(Video, RiskAssessment.video_id == Video.id)
        rk_ins_stmt = rk_ins_stmt.join(Video, RiskAssessment.video_id == Video.id)
    verified_risks = int(db.execute(rk_ver_stmt.where(*risk_filters)).scalar_one())
    insuff_risks = int(db.execute(rk_ins_stmt.where(*risk_filters)).scalar_one())

    safety_score_status = (
        "NO_DATA"
        if (verified_scores == 0 and insuff_scores == 0)
        else (
            f"{verified_scores} verified, {insuff_scores} withheld (INSUFFICIENT_COVERAGE)"
        )
    )
    risk_status = (
        "NO_DATA"
        if (verified_risks == 0 and insuff_risks == 0)
        else (
            f"{verified_risks} verified, {insuff_risks} withheld (INSUFFICIENT_DATA)"
        )
    )

    return AnalyticsCoverageResponse(
        total_jobs=total_jobs,
        completed_jobs=completed_jobs,
        verified_score_count=verified_scores,
        insufficient_coverage_score_count=insuff_scores,
        verified_risk_count=verified_risks,
        insufficient_data_risk_count=insuff_risks,
        safety_score_status=safety_score_status,
        risk_status=risk_status,
        ppe_compliance_available=False,
    )
