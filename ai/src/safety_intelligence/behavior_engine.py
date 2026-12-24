"""Pose-evidence-based behaviour event candidate generation.

This module does not estimate poses or infer behaviour from bounding boxes.
It consumes observations produced by an upstream pose-analysis component.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

from .schemas import CandidateEvent


SUPPORTED_BEHAVIOR_EVENTS = {
    "FALL_LIKE_EVENT",
    "UNSAFE_POSTURE",
}


class BehaviorEngine:
    """Convert validated pose-derived observations into event candidates."""

    def __init__(self, *, min_confidence: float = 0.5) -> None:
        if (
            isinstance(min_confidence, bool)
            or not isinstance(min_confidence, (int, float))
            or not math.isfinite(min_confidence)
            or not 0.0 <= min_confidence <= 1.0
        ):
            raise ValueError("min_confidence must be finite and between 0 and 1")

        self.min_confidence = float(min_confidence)

    def build_candidates(
        self,
        *,
        video_id: str,
        timestamp_sec: float,
        frame_index: int,
        observations: Sequence[Mapping[str, Any]],
    ) -> list[CandidateEvent]:
        """Build candidates from explicit upstream pose-analysis observations.

        Expected observation structure:
        {
            "track_id": 17,
            "event_type": "FALL_LIKE_EVENT",
            "confidence": 0.91,
            "pose_model": "pose-model-name",
            "evidence": {
                "posture_label": "horizontal",
                "keypoint_evidence": ["..."]
            }
        }
        """
        if not isinstance(video_id, str) or not video_id.strip():
            raise ValueError("video_id must be non-empty")

        if (
            isinstance(timestamp_sec, bool)
            or not isinstance(timestamp_sec, (int, float))
            or not math.isfinite(timestamp_sec)
            or timestamp_sec < 0
        ):
            raise ValueError("timestamp_sec must be finite and non-negative")

        if (
            isinstance(frame_index, bool)
            or not isinstance(frame_index, int)
            or frame_index < 0
        ):
            raise ValueError("frame_index must be a non-negative integer")

        candidates: list[CandidateEvent] = []

        for observation in observations:
            if not isinstance(observation, Mapping):
                continue

            track_id = observation.get("track_id")
            if track_id is None:
                continue
            if isinstance(track_id, str) and not track_id.strip():
                continue
            if isinstance(track_id, bool):
                continue

            event_type = observation.get("event_type")
            if event_type not in SUPPORTED_BEHAVIOR_EVENTS:
                continue

            confidence = observation.get("confidence")
            if (
                isinstance(confidence, bool)
                or not isinstance(confidence, (int, float))
                or not math.isfinite(confidence)
                or not 0.0 <= confidence <= 1.0
                or confidence < self.min_confidence
            ):
                continue

            pose_model = observation.get("pose_model")
            evidence = observation.get("evidence")

            if not isinstance(pose_model, str) or not pose_model.strip():
                continue
            if not isinstance(evidence, Mapping) or not evidence:
                continue

            candidates.append(
                CandidateEvent(
                    event_key=(
                        f"BEHAVIOR:{video_id}:{track_id}:{event_type}"
                    ),
                    video_id=video_id,
                    event_type=event_type,
                    timestamp_sec=float(timestamp_sec),
                    track_id=track_id,
                    confidence=float(confidence),
                    evidence_frame_index=frame_index,
                    factors={
                        "evidence_source": "UPSTREAM_POSE_ANALYSIS",
                        "pose_model": pose_model,
                        "pose_evidence": dict(evidence),
                        "validation_status": "UPSTREAM_EVIDENCE_SUPPLIED",
                    },
                )
            )

        return candidates
