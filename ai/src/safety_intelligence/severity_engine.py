"""Configurable severity mapping. Defaults are provisional, not a safety standard."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .schemas import Severity, TemporallyConfirmedEvent


@dataclass(frozen=True)
class SeverityConfig:
    default_by_event: dict[str, Severity] = field(
        default_factory=lambda: {
            "NO_HELMET": "MEDIUM",
            "NO_VEST": "MEDIUM",
            "RESTRICTED_ZONE_INTRUSION": "HIGH",
            "UNSAFE_PROXIMITY": "HIGH",
            "FALL_LIKE_EVENT": "CRITICAL",
        }
    )
    by_zone_criticality: dict[str, Severity] = field(
        default_factory=lambda: {
            "LOW": "LOW",
            "MEDIUM": "MEDIUM",
            "HIGH": "HIGH",
            "CRITICAL": "CRITICAL",
        }
    )


class SeverityEngine:
    def __init__(self, config: SeverityConfig | None = None) -> None:
        self.config = config or SeverityConfig()

    def classify(self, event: TemporallyConfirmedEvent) -> tuple[Severity, str]:
        severity: Severity = self.config.default_by_event.get(event.event_type, "MEDIUM")
        criticality = str(event.factors.get("zone_criticality", "")).upper()
        hazard_level = str(event.factors.get("hazard_level", "")).upper()
        context_level = criticality or hazard_level
        if context_level in self.config.by_zone_criticality:
            mapped = self.config.by_zone_criticality[context_level]
            # Context may increase the configured baseline, but does not reduce it.
            order = {"LOW": 0, "MEDIUM": 1, "HIGH": 2, "CRITICAL": 3}
            if order[mapped] > order[severity]:
                severity = mapped
        reason = f"Default severity for {event.event_type}; context={context_level or 'unspecified'}"
        return severity, reason
