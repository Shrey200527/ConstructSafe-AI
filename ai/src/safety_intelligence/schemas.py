"""Typed data contracts for the backend-neutral Safety Intelligence module."""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Any, Literal

Severity = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
ZoneRelation = Literal["INSIDE", "OUTSIDE", "BOUNDARY"]
VALID_SEVERITIES = {"LOW", "MEDIUM", "HIGH", "CRITICAL"}


@dataclass(frozen=True)
class Zone:
    """A polygon zone expressed in normalized source-frame coordinates [0, 1]."""

    zone_id: str
    name: str
    polygon: tuple[tuple[float, float], ...]
    zone_type: str = "RESTRICTED"
    criticality: Severity = "MEDIUM"

    def __post_init__(self) -> None:
        if not isinstance(self.zone_id, str) or not self.zone_id.strip():
            raise ValueError("zone_id must be non-empty")
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("zone name must be non-empty")
        if not isinstance(self.zone_type, str) or not self.zone_type.strip():
            raise ValueError("zone_type must be non-empty")
        if self.criticality not in VALID_SEVERITIES:
            raise ValueError("criticality must be LOW, MEDIUM, HIGH or CRITICAL")
        if len(self.polygon) < 3:
            raise ValueError("A polygon must contain at least three points")

        points: list[tuple[float, float]] = []
        for point in self.polygon:
            if len(point) != 2:
                raise ValueError("Every polygon point must contain x and y")
            x, y = map(float, point)
            if not (math.isfinite(x) and math.isfinite(y)):
                raise ValueError("Polygon coordinates must be finite")
            if not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0):
                raise ValueError("Normalized polygon coordinates must be in [0, 1]")
            points.append((x, y))

        if len(set(points)) < 3:
            raise ValueError("A polygon must contain at least three distinct points")
        twice_area = sum(
            points[i][0] * points[(i + 1) % len(points)][1]
            - points[(i + 1) % len(points)][0] * points[i][1]
            for i in range(len(points))
        )
        if abs(twice_area) <= 1e-12:
            raise ValueError("Polygon area must be greater than zero")


@dataclass(frozen=True)
class CandidateEvent:
    """Frame-level candidate emitted by a context/hazard engine."""

    event_key: str
    video_id: str
    event_type: str
    timestamp_sec: float
    track_id: int | str | None = None
    zone_id: str | None = None
    confidence: float = 1.0
    evidence_frame_index: int | None = None
    factors: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for field_name in ("event_key", "video_id", "event_type"):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field_name} must be non-empty")
        if not math.isfinite(float(self.timestamp_sec)) or self.timestamp_sec < 0:
            raise ValueError("timestamp_sec must be finite and cannot be negative")
        if not math.isfinite(float(self.confidence)) or not 0.0 <= self.confidence <= 1.0:
            raise ValueError("confidence must be finite and between 0 and 1")
        if self.evidence_frame_index is not None and self.evidence_frame_index < 0:
            raise ValueError("evidence_frame_index cannot be negative")
        if isinstance(self.track_id, str) and not self.track_id.strip():
            raise ValueError("track_id cannot be an empty string")


@dataclass(frozen=True)
class ConfirmedIncident:
    """Confirmed safety event produced by temporal and severity engines."""

    incident_id: str
    event_key: str
    video_id: str
    event_type: str
    track_id: int | str | None
    zone_id: str | None
    start_timestamp_sec: float
    confirmed_timestamp_sec: float
    duration_sec: float
    severity: Severity
    confidence: float
    evidence_frame_index: int | None
    explanation: str
    factors: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "incident_id": self.incident_id,
            "event_key": self.event_key,
            "video_id": self.video_id,
            "event_type": self.event_type,
            "track_id": self.track_id,
            "zone_id": self.zone_id,
            "start_timestamp_sec": self.start_timestamp_sec,
            "confirmed_timestamp_sec": self.confirmed_timestamp_sec,
            "duration_sec": self.duration_sec,
            "severity": self.severity,
            "confidence": self.confidence,
            "evidence_frame_index": self.evidence_frame_index,
            "explanation": self.explanation,
            "factors": self.factors,
            "status": "OPEN",
        }


@dataclass(frozen=True)
class SafetyScoreResult:
    score: float | None
    status: str
    assessment_scope: str
    scope_id: str | None
    incident_count: int
    component_penalties: dict[str, float]
    score_version: str
    explanation: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "score": self.score,
            "status": self.status,
            "assessment_scope": self.assessment_scope,
            "scope_id": self.scope_id,
            "incident_count": self.incident_count,
            "component_penalties": self.component_penalties,
            "score_version": self.score_version,
            "explanation": self.explanation,
        }


@dataclass(frozen=True)
class RiskAssessment:
    zone_id: str
    risk_level: str
    risk_score: float | None
    incident_count: int
    severity_weighted_count: float | None
    contributors: tuple[str, ...]
    method: str = "RULE_BASED_RECURRENT_RISK"

    def to_dict(self) -> dict[str, Any]:
        return {
            "zone_id": self.zone_id,
            "risk_level": self.risk_level,
            "risk_score": self.risk_score,
            "incident_count": self.incident_count,
            "severity_weighted_count": self.severity_weighted_count,
            "contributors": list(self.contributors),
            "method": self.method,
        }


@dataclass(frozen=True)
class TemporallyConfirmedEvent:
    """An event that has satisfied temporal confirmation, before severity."""

    occurrence_key: str
    grouping_key: str
    video_id: str
    event_type: str
    track_id: int | str | None
    zone_id: str | None
    start_timestamp_sec: float
    confirmed_timestamp_sec: float
    duration_sec: float
    observation_count: int
    confidence: float
    evidence_frame_index: int | None
    factors: dict[str, Any] = field(default_factory=dict)
