"""Transparent, configurable Construction Safety Score.

Default penalties are engineering placeholders only. They must be reviewed and
calibrated with the mentor/safety domain guidance before operational use.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
import math
from typing import Any, Iterable

from .schemas import ConfirmedIncident, SafetyScoreResult


@dataclass(frozen=True)
class ScoringConfig:
    score_version: str = "0.1-provisional"
    base_penalties: dict[str, float] = field(
        default_factory=lambda: {
            "NO_HELMET": 8.0,
            "NO_VEST": 5.0,
            "RESTRICTED_ZONE_INTRUSION": 8.0,
            "UNSAFE_PROXIMITY": 10.0,
            "FALL_LIKE_EVENT": 15.0,
        }
    )
    severity_multipliers: dict[str, float] = field(
        default_factory=lambda: {
            "LOW": 0.5,
            "MEDIUM": 1.0,
            "HIGH": 1.5,
            "CRITICAL": 2.0,
        }
    )
    duration_scale_sec: float = 10.0
    max_duration_multiplier: float = 2.0
    recurrence_penalty_per_repeat: float = 1.0
    max_recurrence_penalty: float = 10.0
    max_category_penalty: float = 40.0

    def __post_init__(self) -> None:
        scalar_values = (
            self.duration_scale_sec, self.max_duration_multiplier,
            self.recurrence_penalty_per_repeat, self.max_recurrence_penalty,
            self.max_category_penalty,
            *self.base_penalties.values(), *self.severity_multipliers.values(),
        )
        if not all(math.isfinite(float(value)) for value in scalar_values):
            raise ValueError("Scoring configuration values must be finite")
        if self.duration_scale_sec < 0 or self.max_duration_multiplier < 1:
            raise ValueError("Duration scale must be non-negative and multiplier must be at least 1")
        if any(value < 0 for value in (*self.base_penalties.values(), *self.severity_multipliers.values())):
            raise ValueError("Scoring penalties and severity multipliers cannot be negative")
        if min(self.recurrence_penalty_per_repeat, self.max_recurrence_penalty, self.max_category_penalty) < 0:
            raise ValueError("Penalty caps and recurrence penalty cannot be negative")


class SafetyScoreEngine:
    CATEGORY_BY_EVENT = {
        "NO_HELMET": "ppe_penalty",
        "NO_VEST": "ppe_penalty",
        "NO_GLOVES": "ppe_penalty",
        "NO_BOOTS": "ppe_penalty",
        "NO_GOGGLES": "ppe_penalty",
        "RESTRICTED_ZONE_INTRUSION": "zone_penalty",
        "UNSAFE_PROXIMITY": "proximity_penalty",
        "FALL_LIKE_EVENT": "behavior_penalty",
        "UNSAFE_CLIMBING": "behavior_penalty",
    }

    def __init__(self, config: ScoringConfig | None = None) -> None:
        self.config = config or ScoringConfig()

    @staticmethod
    def _get(item: ConfirmedIncident | dict[str, Any], key: str, default: Any = None) -> Any:
        return item.get(key, default) if isinstance(item, dict) else getattr(item, key, default)

    def calculate(
        self,
        incidents: Iterable[ConfirmedIncident | dict[str, Any]],
        *,
        assessment_scope: str = "video",
        scope_id: str | None = None,
        coverage_verified: bool = False,
        window_start_sec: float | None = None,
        window_end_sec: float | None = None,
    ) -> SafetyScoreResult:
        if window_start_sec is not None and (not math.isfinite(window_start_sec) or window_start_sec < 0):
            raise ValueError("window_start_sec must be finite and non-negative")
        if window_end_sec is not None and (not math.isfinite(window_end_sec) or window_end_sec < 0):
            raise ValueError("window_end_sec must be finite and non-negative")
        if window_start_sec is not None and window_end_sec is not None and window_start_sec > window_end_sec:
            raise ValueError("window_start_sec cannot be after window_end_sec")
        if not coverage_verified:
            known_incident_ids = set()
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

                if assessment_scope == "video" and scope_id is not None:
                    if self._get(incident, "video_id") != scope_id:
                        continue

                if assessment_scope == "zone" and scope_id is not None:
                    if self._get(incident, "zone_id") != scope_id:
                        continue

                unique_id = str(
                    self._get(
                        incident,
                        "incident_id",
                        self._get(incident, "event_key", ""),
                    )
                )

                if unique_id and unique_id in known_incident_ids:
                    continue

                if unique_id:
                    known_incident_ids.add(unique_id)

                known_incident_count += 1
            return SafetyScoreResult(
                score=None,
                status="INSUFFICIENT_COVERAGE",
                assessment_scope=assessment_scope,
                scope_id=scope_id,
                incident_count=known_incident_count,
                component_penalties={
                    "ppe_penalty": 0.0,
                    "zone_penalty": 0.0,
                    "proximity_penalty": 0.0,
                    "behavior_penalty": 0.0,
                    "recurrence_penalty": 0.0,
                },
                score_version=self.config.score_version,
                explanation="A score is withheld until adequate video/assessment coverage is confirmed.",
            )

        selected: list[ConfirmedIncident | dict[str, Any]] = []
        seen_ids: set[str] = set()
        for incident in incidents:
            status = self._get(incident, "confirmation_status", "CONFIRMED")
            if status != "CONFIRMED":
                continue
            timestamp = float(self._get(incident, "confirmed_timestamp_sec", 0.0))
            if window_start_sec is not None and timestamp < window_start_sec:
                continue
            if window_end_sec is not None and timestamp > window_end_sec:
                continue
            if assessment_scope == "video" and scope_id is not None:
                if self._get(incident, "video_id") != scope_id:
                    continue
            if assessment_scope == "zone" and scope_id is not None:
                if self._get(incident, "zone_id") != scope_id:
                    continue
            unique_id = str(self._get(incident, "incident_id", self._get(incident, "event_key", "")))
            if unique_id and unique_id in seen_ids:
                continue
            if unique_id:
                seen_ids.add(unique_id)
            selected.append(incident)

        components = {
            "ppe_penalty": 0.0,
            "zone_penalty": 0.0,
            "proximity_penalty": 0.0,
            "behavior_penalty": 0.0,
            "recurrence_penalty": 0.0,
        }
        recurrence: dict[tuple[str, str | None], int] = defaultdict(int)
        for incident in selected:
            event_type = str(self._get(incident, "event_type", "UNKNOWN"))
            severity = str(self._get(incident, "severity", "MEDIUM"))
            duration = max(0.0, float(self._get(incident, "duration_sec", 0.0)))
            zone_id = self._get(incident, "zone_id")
            category = self.CATEGORY_BY_EVENT.get(event_type)
            base = self.config.base_penalties.get(event_type, 0.0)
            severity_factor = self.config.severity_multipliers.get(severity, 1.0)
            duration_factor = 1.0
            if self.config.duration_scale_sec > 0:
                duration_factor += min(
                    duration / self.config.duration_scale_sec,
                    max(0.0, self.config.max_duration_multiplier - 1.0),
                )
            if category is not None:
                components[category] += base * severity_factor * duration_factor
            recurrence[(event_type, zone_id)] += 1

        recurrence_penalty = sum(
            max(0, count - 1) * self.config.recurrence_penalty_per_repeat
            for count in recurrence.values()
        )
        components["recurrence_penalty"] = min(
            recurrence_penalty, self.config.max_recurrence_penalty
        )
        for key in ("ppe_penalty", "zone_penalty", "proximity_penalty", "behavior_penalty"):
            components[key] = min(components[key], self.config.max_category_penalty)
        total_penalty = sum(components.values())
        score = round(max(0.0, min(100.0, 100.0 - total_penalty)), 2)
        return SafetyScoreResult(
            score=score,
            status="CALCULATED",
            assessment_scope=assessment_scope,
            scope_id=scope_id,
            incident_count=len(selected),
            component_penalties={k: round(v, 2) for k, v in components.items()},
            score_version=self.config.score_version,
            explanation=(
                "Score is a configurable decision-support indicator computed from confirmed incidents. "
                "It is not a certified safety rating; penalty weights require domain review and calibration."
            ),
        )
