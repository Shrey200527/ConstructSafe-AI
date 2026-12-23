"""Build backend-neutral incident payloads from temporally confirmed events."""

from __future__ import annotations

from uuid import uuid4

from .schemas import ConfirmedIncident, TemporallyConfirmedEvent
from .severity_engine import SeverityEngine


class IncidentBuilder:
    def __init__(self, severity_engine: SeverityEngine | None = None) -> None:
        self.severity_engine = severity_engine or SeverityEngine()

    def build(self, event: TemporallyConfirmedEvent) -> ConfirmedIncident:
        severity, severity_reason = self.severity_engine.classify(event)
        explanation = (
            f"{event.event_type} confirmed after {event.observation_count} observations "
            f"over {event.duration_sec:.2f}s. {severity_reason}."
        )
        factors = {
            **event.factors,
            "observation_count": event.observation_count,
            "grouping_key": event.grouping_key,
            "severity_reason": severity_reason,
        }
        return ConfirmedIncident(
            incident_id=f"INC-{uuid4().hex[:12].upper()}",
            event_key=event.occurrence_key,
            video_id=event.video_id,
            event_type=event.event_type,
            track_id=event.track_id,
            zone_id=event.zone_id,
            start_timestamp_sec=event.start_timestamp_sec,
            confirmed_timestamp_sec=event.confirmed_timestamp_sec,
            duration_sec=event.duration_sec,
            severity=severity,
            confidence=event.confidence,
            evidence_frame_index=event.evidence_frame_index,
            explanation=explanation,
            factors=factors,
        )
