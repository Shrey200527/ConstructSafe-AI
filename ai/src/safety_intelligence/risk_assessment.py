"""Explainable rule-based recurring-risk aggregation by zone."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
import math
from typing import Any, Iterable

from .schemas import ConfirmedIncident, RiskAssessment


@dataclass(frozen=True)
class RiskConfig:
    severity_weights: dict[str, float] = field(
        default_factory=lambda: {"LOW": 1.0, "MEDIUM": 2.0, "HIGH": 3.0, "CRITICAL": 4.0}
    )
    low_max_weighted_count: float = 2.0
    medium_max_weighted_count: float = 5.0
    repeated_type_threshold: int = 2
    critical_event_for_high_risk: bool = True

    def __post_init__(self) -> None:
        values = (*self.severity_weights.values(), self.low_max_weighted_count, self.medium_max_weighted_count)
        if not all(math.isfinite(float(value)) for value in values):
            raise ValueError("Risk configuration values must be finite")
        if any(value < 0 for value in self.severity_weights.values()):
            raise ValueError("Severity weights cannot be negative")
        if self.low_max_weighted_count < 0 or self.medium_max_weighted_count < self.low_max_weighted_count:
            raise ValueError("Risk thresholds must be non-negative and ordered")
        if self.repeated_type_threshold < 1:
            raise ValueError("repeated_type_threshold must be at least 1")


class RecurringRiskEngine:
    """Summarize historical confirmed events; this is not accident prediction."""

    @staticmethod
    def _get(item: ConfirmedIncident | dict[str, Any], key: str, default: Any = None) -> Any:
        return item.get(key, default) if isinstance(item, dict) else getattr(item, key, default)

    def __init__(self, config: RiskConfig | None = None) -> None:
        self.config = config or RiskConfig()

    def assess(
        self,
        incidents: Iterable[ConfirmedIncident | dict[str, Any]],
        *,
        window_start_sec: float | None = None,
        window_end_sec: float | None = None,
        coverage_verified: bool = False,
    ) -> list[RiskAssessment]:
        if window_start_sec is not None and (not math.isfinite(window_start_sec) or window_start_sec < 0):
            raise ValueError("window_start_sec must be finite and non-negative")
        if window_end_sec is not None and (not math.isfinite(window_end_sec) or window_end_sec < 0):
            raise ValueError("window_end_sec must be finite and non-negative")
        if window_start_sec is not None and window_end_sec is not None and window_start_sec > window_end_sec:
            raise ValueError("window_start_sec cannot be after window_end_sec")
        if not coverage_verified:
            known_incident_count = 0

            for incident in incidents:
                if self._get(
                    incident, "confirmation_status", "CONFIRMED"
                ) != "CONFIRMED":
                    continue

                timestamp = float(
                    self._get(incident, "confirmed_timestamp_sec", 0.0)
                )

                if window_start_sec is not None and timestamp < window_start_sec:
                    continue
                if window_end_sec is not None and timestamp > window_end_sec:
                    continue

                known_incident_count += 1
            return [RiskAssessment(
                zone_id="ALL",
                risk_level="INSUFFICIENT_DATA",
                risk_score=None,
                incident_count=known_incident_count,
                severity_weighted_count=None,
                contributors=("Assessment coverage has not been verified.",),
            )]

        grouped: dict[str, list[ConfirmedIncident | dict[str, Any]]] = defaultdict(list)
        for incident in incidents:
            if self._get(incident, "confirmation_status", "CONFIRMED") != "CONFIRMED":
                continue
            timestamp = float(self._get(incident, "confirmed_timestamp_sec", 0.0))
            if window_start_sec is not None and timestamp < window_start_sec:
                continue
            if window_end_sec is not None and timestamp > window_end_sec:
                continue
            zone_id = self._get(incident, "zone_id") or "UNASSIGNED"
            grouped[str(zone_id)].append(incident)

        results: list[RiskAssessment] = []
        for zone_id, zone_events in sorted(grouped.items()):
            type_counts = Counter(str(self._get(e, "event_type", "UNKNOWN")) for e in zone_events)
            severity_counts = Counter(str(self._get(e, "severity", "MEDIUM")) for e in zone_events)
            weighted = sum(self.config.severity_weights.get(sev, 1.0) for sev in severity_counts.elements())
            contributors: list[str] = []
            repeated = [event for event, count in type_counts.items() if count >= self.config.repeated_type_threshold]
            if repeated:
                contributors.append("Repeated event types: " + ", ".join(sorted(repeated)))
            if severity_counts.get("HIGH", 0) or severity_counts.get("CRITICAL", 0):
                contributors.append(
                    f"{severity_counts.get('HIGH', 0)} high and {severity_counts.get('CRITICAL', 0)} critical incidents observed."
                )
            if len(zone_events) >= 3:
                contributors.append("Multiple confirmed incidents occurred in this zone during the assessment window.")

            if self.config.critical_event_for_high_risk and severity_counts.get("CRITICAL", 0):
                risk_level = "HIGH"
            elif weighted <= self.config.low_max_weighted_count:
                risk_level = "LOW"
            elif weighted <= self.config.medium_max_weighted_count:
                risk_level = "MEDIUM"
            else:
                risk_level = "HIGH"
            if not contributors:
                contributors.append("No configured recurrence or high-severity trigger was observed in this window.")
            results.append(RiskAssessment(
                zone_id=zone_id,
                risk_level=risk_level,
                risk_score=round(weighted, 2),
                incident_count=len(zone_events),
                severity_weighted_count=round(weighted, 2),
                contributors=tuple(contributors),
            ))

        if not results:
            results.append(RiskAssessment(
                zone_id="ALL",
                risk_level="INSUFFICIENT_DATA",
                risk_score=None,
                incident_count=0,
                severity_weighted_count=None,
                contributors=("No confirmed incidents were supplied for this window; this is not proof of a safe site.",),
            ))
        return results
