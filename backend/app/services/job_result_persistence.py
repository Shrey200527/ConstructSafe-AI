"""Shared persistence for finalized processing results.

Single implementation used by BOTH result-ingestion paths:

* ``POST /api/v1/jobs/{job_id}/results`` (external worker submissions), and
* ``backend/app/worker.py`` (the built-in background worker), which calls
  :func:`persist_finalized_results` after Member 1 inference + Member 2
  safety analysis instead of duplicating this logic.

The service performs writes only — callers own the transaction boundary
(``db.commit()``/``db.rollback()``) and error-to-HTTP mapping. Incident
rows are deduplicated by ``(video_id, event_key)`` both against existing
rows and within the incoming payload; empty incident lists persist score
and risk rows only and never fabricate incidents.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.base import utc_now
from ..db.models import Incident, ProcessingJob, RiskAssessment, SafetyScore, Zone


@dataclass(frozen=True)
class PersistedResults:
    """Counts and row IDs produced by :func:`persist_finalized_results`."""

    incidents_created: int
    incidents_skipped_duplicates: int
    safety_score_id: UUID
    risk_assessment_ids: list[UUID]


def resolve_zone_pk(db: Session, zone_ref: str | None) -> UUID | None:
    """Resolve a Member 2 zone string to ``zones.id``.

    Sentinel values like "ALL"/"UNASSIGNED" simply find no row and stay
    NULL; no fake zone records are created.
    """
    if zone_ref is None:
        return None
    return db.execute(
        select(Zone.id).where(Zone.zone_id == zone_ref)
    ).scalar_one_or_none()


def resolve_zone_pks(
    db: Session, zone_refs: Iterable[str | None]
) -> dict[str | None, UUID | None]:
    """Batch-resolve zone references to primary keys."""
    return {ref: resolve_zone_pk(db, ref) for ref in set(zone_refs)}


def existing_event_keys(
    db: Session, video_id: UUID, event_keys: Iterable[str]
) -> set[str]:
    """Return the subset of ``event_keys`` already stored for ``video_id``."""
    keys = set(event_keys)
    if not keys:
        return set()
    return set(
        db.execute(
            select(Incident.event_key).where(
                Incident.video_id == video_id,
                Incident.event_key.in_(keys),
            )
        ).scalars().all()
    )


def _incident_mapping(item: Any) -> Mapping[str, Any]:
    """Accept pydantic payloads or plain dicts uniformly."""
    if isinstance(item, Mapping):
        return item
    return item.model_dump()


def persist_finalized_results(
    db: Session,
    *,
    job: ProcessingJob,
    incidents: Iterable[Any],
    safety_score: Mapping[str, Any],
    risk_assessments: Iterable[Mapping[str, Any]],
    coverage_verified: bool,
    frames_processed: int | None = None,
    window_start_sec: float | None = None,
    window_end_sec: float | None = None,
    model_name: str | None = None,
    model_version: str | None = None,
    pipeline_version: str | None = None,
    stage: str | None = None,
    progress_pct: float | None = None,
) -> PersistedResults:
    """Persist incidents, safety score, risk assessments and complete the job.

    All writes share the caller's transaction; nothing is committed here.
    ``incidents``/``safety_score``/``risk_assessments`` accept either
    ``Mapping`` payloads (worker path, ``finalize()`` dicts) or pydantic
    models (API path) with the documented field names.
    """
    video_id = job.video_id
    incident_items = [_incident_mapping(item) for item in incidents]
    score = _incident_mapping(safety_score)
    risk_items = [
        item if isinstance(item, Mapping) else item.model_dump()
        for item in risk_assessments
    ]

    zone_refs = {
        item.get("zone_id") for item in incident_items if item.get("zone_id") is not None
    } | {risk.get("zone_id") for risk in risk_items}
    if score.get("assessment_scope") == "zone" and score.get("scope_id") is not None:
        zone_refs.add(score.get("scope_id"))
    zone_pk_by_ref = resolve_zone_pks(db, zone_refs)

    # Deduplicate: skip event_keys already stored for this video or repeated
    # within this payload.
    payload_keys = [item["event_key"] for item in incident_items]
    stored_keys = existing_event_keys(db, video_id, payload_keys)
    seen_keys: set[str] = set()
    new_incidents: list[Mapping[str, Any]] = []
    duplicates = 0
    for item in incident_items:
        key = item["event_key"]
        if key in stored_keys or key in seen_keys:
            duplicates += 1
            continue
        seen_keys.add(key)
        new_incidents.append(item)

    for item in new_incidents:
        track_id = item.get("track_id")
        db.add(
            Incident(
                source_incident_id=item["incident_id"],
                video_id=video_id,
                job_id=job.id,
                zone_pk=zone_pk_by_ref.get(item.get("zone_id")),
                zone_id=item.get("zone_id"),
                event_key=item["event_key"],
                event_type=item["event_type"],
                track_id=str(track_id) if track_id is not None else None,
                start_timestamp_sec=float(item["start_timestamp_sec"]),
                confirmed_timestamp_sec=float(item["confirmed_timestamp_sec"]),
                duration_sec=float(item["duration_sec"]),
                severity=item["severity"],
                confidence=float(item["confidence"]),
                evidence_frame_index=item.get("evidence_frame_index"),
                explanation=item["explanation"],
                factors=item.get("factors") or {},
                # Engine eligibility gate: ingested rows come from
                # finalize(), i.e. temporally confirmed incidents only.
                confirmation_status="CONFIRMED",
                status=item.get("status", "OPEN"),
            )
        )

    score_zone_pk = (
        zone_pk_by_ref.get(score.get("scope_id"))
        if score.get("assessment_scope") == "zone"
        else None
    )
    score_row = SafetyScore(
        video_id=video_id,
        zone_pk=score_zone_pk,
        job_id=job.id,
        assessment_scope=score["assessment_scope"],
        scope_id=score.get("scope_id"),
        score=score.get("score"),
        status=score["status"],
        coverage_verified=coverage_verified,
        incident_count=int(score["incident_count"]),
        component_penalties=score.get("component_penalties") or {},
        score_version=score["score_version"],
        window_start_sec=window_start_sec,
        window_end_sec=window_end_sec,
        explanation=score["explanation"],
    )
    db.add(score_row)
    db.flush()

    risk_ids: list[UUID] = []
    for risk in risk_items:
        risk_row = RiskAssessment(
            video_id=video_id,
            zone_pk=zone_pk_by_ref.get(risk.get("zone_id")),
            job_id=job.id,
            zone_ref=risk["zone_id"],
            risk_level=risk["risk_level"],
            risk_score=risk.get("risk_score"),
            incident_count=int(risk["incident_count"]),
            severity_weighted_count=risk.get("severity_weighted_count"),
            contributors=risk.get("contributors") or [],
            method=risk.get("method", "RULE_BASED_RECURRENT_RISK"),
            coverage_verified=coverage_verified,
            window_start_sec=window_start_sec,
            window_end_sec=window_end_sec,
        )
        db.add(risk_row)
        db.flush()
        risk_ids.append(risk_row.id)

    now = utc_now()
    job.status = "COMPLETED"
    job.completed_at = now
    job.coverage_verified = coverage_verified
    if frames_processed is not None:
        job.frames_processed = frames_processed
    if job.started_at is None:
        job.started_at = now
    if stage is not None:
        job.stage = stage
    if progress_pct is not None:
        job.progress_pct = progress_pct
    if model_name is not None:
        job.model_name = model_name
    if model_version is not None:
        job.model_version = model_version
    if pipeline_version is not None:
        job.pipeline_version = pipeline_version
    job.updated_at = now

    return PersistedResults(
        incidents_created=len(new_incidents),
        incidents_skipped_duplicates=duplicates,
        safety_score_id=score_row.id,
        risk_assessment_ids=risk_ids,
    )
