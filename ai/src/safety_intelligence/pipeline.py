
"""Orchestrate safety-intelligence engines without backend/database coupling."""

from __future__ import annotations

from collections.abc import Sequence
import math
from typing import Any

from .incident_builder import IncidentBuilder
from .proximity_engine import ProximityEngine
from .ppe_violation_engine import PPEViolationEngine
from .risk_assessment import RecurringRiskEngine
from .safety_score import SafetyScoreEngine
from .schemas import CandidateEvent, Zone
from .temporal_engine import TemporalEventEngine, TemporalConfig
from .zone_engine import ZoneEngine
from .behavior_engine import BehaviorEngine


class SafetyIntelligencePipeline:
    """Consume tracked detections, PPE observations and configured zones."""

    def __init__(
        self,
        *,
        temporal_config: TemporalConfig | None = None,
        incident_builder: IncidentBuilder | None = None,
        score_engine: SafetyScoreEngine | None = None,
        risk_engine: RecurringRiskEngine | None = None,
        ppe_violation_engine: PPEViolationEngine | None = None,
        behavior_engine: BehaviorEngine | None = None,
    ) -> None:
        self.zone_engine = ZoneEngine()
        self.proximity_engine = ProximityEngine()
        self.ppe_violation_engine = ppe_violation_engine or PPEViolationEngine()
        self.behavior_engine = behavior_engine or BehaviorEngine()
        self.temporal_engine = TemporalEventEngine(temporal_config)
        self.incident_builder = incident_builder or IncidentBuilder()
        self.score_engine = score_engine or SafetyScoreEngine()
        self.risk_engine = risk_engine or RecurringRiskEngine()
        self._incidents: list[dict[str, Any]] = []
        self._video_id: str | None = None

    def process_frame(
        self,
        *,
        video_id: str,
        timestamp_sec: float,
        frame_index: int,
        frame_width: int,
        frame_height: int,
        person_detections: Sequence[dict[str, Any]],
        zones: Sequence[Zone],
        additional_candidates: Sequence[CandidateEvent] = (),
        ppe_observations: Sequence[dict[str, Any]] = (),
        behavior_observations: Sequence[dict[str, Any]] = (),
    ) -> list[dict[str, Any]]:
        if not isinstance(video_id, str) or not video_id.strip():
            raise ValueError("video_id must be non-empty")
        if not math.isfinite(timestamp_sec) or timestamp_sec < 0:
            raise ValueError("timestamp_sec must be finite and non-negative")
        if not isinstance(frame_index, int) or isinstance(frame_index, bool) or frame_index < 0:
            raise ValueError("frame_index must be a non-negative integer")
        if frame_width <= 0 or frame_height <= 0:
            raise ValueError("frame dimensions must be positive")

        if self._video_id is None:
            self._video_id = video_id
        elif self._video_id != video_id:
            raise ValueError(
                "Create/reset the pipeline for each video; state must not cross videos"
            )

        candidates: list[CandidateEvent] = []

        for candidate in additional_candidates:
            if candidate.video_id != video_id:
                raise ValueError(
                    "additional candidate video_id must match the active pipeline video"
                )
            candidates.append(candidate)

        # Convert explicitly validated PPE absence observations into candidates.
        ppe_candidates = self.ppe_violation_engine.build_candidates(
            video_id=video_id,
            timestamp_sec=timestamp_sec,
            frame_index=frame_index,
            observations=ppe_observations,
        )
        candidates.extend(ppe_candidates)
        # Behaviour candidates require explicit upstream pose evidence.
        behavior_candidates = self.behavior_engine.build_candidates(
            video_id=video_id,
            timestamp_sec=timestamp_sec,
            frame_index=frame_index,
            observations=behavior_observations,
        )
        candidates.extend(behavior_candidates)
        for person in person_detections:
            track_id = person.get("track_id")
            if track_id is None:
                continue
            if isinstance(track_id, str) and not track_id.strip():
                raise ValueError("tracked person track_id cannot be empty")

            confidence = float(person.get("confidence", 1.0))
            if not math.isfinite(confidence) or not 0.0 <= confidence <= 1.0:
                raise ValueError(
                    "person detection confidence must be finite and in [0, 1]"
                )

            bbox = person["bbox_xyxy"]

            zone_candidates, _relations = self.zone_engine.evaluate_person(
                video_id=video_id,
                timestamp_sec=timestamp_sec,
                frame_index=frame_index,
                bbox_xyxy=bbox,
                frame_width=frame_width,
                frame_height=frame_height,
                track_id=track_id,
                zones=zones,
                detection_confidence=confidence,
            )

            proximity_candidates = self.proximity_engine.evaluate_worker(
                video_id=video_id,
                timestamp_sec=timestamp_sec,
                frame_index=frame_index,
                track_id=track_id,
                bbox_xyxy=bbox,
                frame_width=frame_width,
                frame_height=frame_height,
                danger_zones=zones,
                detection_confidence=confidence,
            )

            candidates.extend(zone_candidates)
            candidates.extend(proximity_candidates)

        temporally_confirmed = self.temporal_engine.process_frame(
            timestamp_sec, candidates
        )

        new_incidents = [
            self.incident_builder.build(event).to_dict()
            for event in temporally_confirmed
        ]
        self._incidents.extend(new_incidents)
        return new_incidents

    def finalize(
        self,
        *,
        final_timestamp_sec: float,
        coverage_verified: bool = False,
        assessment_scope: str = "video",
        scope_id: str | None = None,
    ) -> dict[str, Any]:
        self.temporal_engine.finish(final_timestamp_sec)

        score = self.score_engine.calculate(
            self._incidents,
            assessment_scope=assessment_scope,
            scope_id=scope_id or self._video_id,
            coverage_verified=coverage_verified,
        )

        risk = self.risk_engine.assess(
            self._incidents,
            coverage_verified=coverage_verified,
        )

        return {
            "video_id": self._video_id,
            "incidents": list(self._incidents),
            "safety_score": score.to_dict(),
            "risk_assessments": [item.to_dict() for item in risk],
        }

    def reset(self) -> None:
        self.temporal_engine.reset()
        self._incidents.clear()
        self._video_id = None
