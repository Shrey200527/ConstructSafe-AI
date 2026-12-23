"""Stateful temporal confirmation, debounce and cooldown engine."""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Any

from .schemas import CandidateEvent, TemporallyConfirmedEvent


@dataclass(frozen=True)
class EventThreshold:
    min_duration_sec: float = 1.0
    min_observations: int = 3
    min_confidence: float = 0.50

    def __post_init__(self) -> None:
        if not math.isfinite(self.min_duration_sec) or self.min_duration_sec < 0 or self.min_observations < 1:
            raise ValueError("Invalid temporal threshold")
        if not math.isfinite(self.min_confidence) or not 0 <= self.min_confidence <= 1:
            raise ValueError("min_confidence must be finite and between 0 and 1")


@dataclass(frozen=True)
class TemporalConfig:
    default_threshold: EventThreshold = EventThreshold()
    thresholds_by_event: dict[str, EventThreshold] = field(default_factory=dict)
    max_gap_sec: float = 1.0
    cooldown_sec: float = 5.0

    def __post_init__(self) -> None:
        if not math.isfinite(self.max_gap_sec) or not math.isfinite(self.cooldown_sec):
            raise ValueError("max_gap_sec and cooldown_sec must be finite")
        if self.max_gap_sec < 0 or self.cooldown_sec < 0:
            raise ValueError("max_gap_sec and cooldown_sec cannot be negative")

    def threshold_for(self, event_type: str) -> EventThreshold:
        return self.thresholds_by_event.get(event_type, self.default_threshold)


@dataclass
class _EventState:
    start_timestamp_sec: float
    last_seen_timestamp_sec: float
    observation_count: int
    max_confidence: float
    evidence_frame_index: int | None
    factors: dict[str, Any]
    confirmed: bool = False
    active: bool = True
    cooldown_until: float = 0.0


class TemporalEventEngine:
    """Confirm a continuous candidate stream once, then suppress duplicates.

    Call process_frame once for each sampled source-video timestamp. An event
    stream is grouped by CandidateEvent.event_key. Missing candidates count as
    absent; gaps, re-arming and cooldown are controlled through TemporalConfig.
    """

    def __init__(self, config: TemporalConfig | None = None) -> None:
        self.config = config or TemporalConfig()
        self._states: dict[str, _EventState] = {}
        self._last_timestamp_sec: float | None = None

    def process_frame(
        self, timestamp_sec: float, candidates: list[CandidateEvent]
    ) -> list[TemporallyConfirmedEvent]:
        if not math.isfinite(timestamp_sec) or timestamp_sec < 0:
            raise ValueError("timestamp_sec must be finite and cannot be negative")
        if self._last_timestamp_sec is not None and timestamp_sec < self._last_timestamp_sec:
            raise ValueError("Frames must be processed in non-decreasing timestamp order")
        for candidate in candidates:
            if abs(candidate.timestamp_sec - timestamp_sec) > 1e-6:
                raise ValueError("Candidate timestamp must match process_frame timestamp")
        self._last_timestamp_sec = timestamp_sec

        # Expire states that have not been observed within the allowed gap.
        for state in self._states.values():
            if state.active and timestamp_sec - state.last_seen_timestamp_sec > self.config.max_gap_sec:
                state.active = False
                state.cooldown_until = state.last_seen_timestamp_sec + self.config.cooldown_sec

        confirmed: list[TemporallyConfirmedEvent] = []
        seen_this_frame: set[str] = set()
        for candidate in candidates:
            key = candidate.event_key
            if key in seen_this_frame:
                continue
            seen_this_frame.add(key)

            state = self._states.get(key)
            if state is not None and state.active:
                # Equal timestamps are permitted but do not inflate observations.
                if timestamp_sec > state.last_seen_timestamp_sec:
                    state.observation_count += 1
                    state.last_seen_timestamp_sec = timestamp_sec
                    if candidate.confidence >= state.max_confidence:
                        state.max_confidence = candidate.confidence
                        state.evidence_frame_index = candidate.evidence_frame_index
                    state.factors = {**state.factors, **candidate.factors}
            else:
                if state is not None and timestamp_sec < state.cooldown_until:
                    continue
                state = _EventState(
                    start_timestamp_sec=timestamp_sec,
                    last_seen_timestamp_sec=timestamp_sec,
                    observation_count=1,
                    max_confidence=candidate.confidence,
                    evidence_frame_index=candidate.evidence_frame_index,
                    factors=dict(candidate.factors),
                )
                self._states[key] = state

            threshold = self.config.threshold_for(candidate.event_type)
            duration = state.last_seen_timestamp_sec - state.start_timestamp_sec
            if (
                not state.confirmed
                and state.max_confidence >= threshold.min_confidence
                and state.observation_count >= threshold.min_observations
                and duration >= threshold.min_duration_sec
            ):
                state.confirmed = True
                occurrence_key = f"{key}|start={state.start_timestamp_sec:.3f}"
                confirmed.append(
                    TemporallyConfirmedEvent(
                        occurrence_key=occurrence_key,
                        grouping_key=key,
                        video_id=candidate.video_id,
                        event_type=candidate.event_type,
                        track_id=candidate.track_id,
                        zone_id=candidate.zone_id,
                        start_timestamp_sec=state.start_timestamp_sec,
                        confirmed_timestamp_sec=timestamp_sec,
                        duration_sec=duration,
                        observation_count=state.observation_count,
                        confidence=state.max_confidence,
                        evidence_frame_index=state.evidence_frame_index,
                        factors=dict(state.factors),
                    )
                )
        return confirmed

    def finish(self, final_timestamp_sec: float) -> None:
        """Close active streams; incomplete streams are not promoted to incidents."""
        if not math.isfinite(final_timestamp_sec) or final_timestamp_sec < 0:
            raise ValueError("final_timestamp_sec must be finite and non-negative")
        if self._last_timestamp_sec is not None and final_timestamp_sec < self._last_timestamp_sec:
            raise ValueError("final_timestamp_sec cannot precede the last processed frame")
        for state in self._states.values():
            if state.active:
                state.active = False
                state.cooldown_until = state.last_seen_timestamp_sec + self.config.cooldown_sec

    def reset(self) -> None:
        """Clear temporal state before processing another video/session."""
        self._states.clear()
        self._last_timestamp_sec = None
