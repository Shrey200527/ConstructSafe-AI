
"""Generate PPE violation candidates from explicitly validated PPE states.

This module does not infer absence from missing detections. An ABSENT state
must carry explicit validated absence evidence from an upstream component.
"""

from __future__ import annotations

import math
from typing import Any, Sequence

from .schemas import CandidateEvent


class PPEViolationEngine:
    """Convert validated per-worker PPE observations into frame candidates."""

    PPE_EVENT_TYPES = {
        "helmet": "NO_HELMET",
        "vest": "NO_VEST",
    }

    def build_candidates(
        self,
        *,
        video_id: str,
        timestamp_sec: float,
        frame_index: int,
        observations: Sequence[dict[str, Any]],
    ) -> list[CandidateEvent]:
        if not isinstance(video_id, str) or not video_id.strip():
            raise ValueError("video_id must be non-empty")
        if not math.isfinite(timestamp_sec) or timestamp_sec < 0:
            raise ValueError("timestamp_sec must be finite and non-negative")
        if not isinstance(frame_index, int) or isinstance(frame_index, bool) or frame_index < 0:
            raise ValueError("frame_index must be a non-negative integer")

        candidates: list[CandidateEvent] = []

        for observation in observations:
            if not isinstance(observation, dict):
                raise ValueError("Each PPE observation must be a dictionary")

            track_id = observation.get("track_id")
            if track_id is None or (
                isinstance(track_id, str) and not track_id.strip()
            ):
                # Frame-local detections cannot safely establish a persistent
                # worker violation across multiple observations.
                continue

            statuses = observation.get("ppe_status", {})
            evidence_by_kind = observation.get("ppe_evidence", {})

            if not isinstance(statuses, dict) or not isinstance(evidence_by_kind, dict):
                raise ValueError("ppe_status and ppe_evidence must be dictionaries")

            for kind, event_type in self.PPE_EVENT_TYPES.items():
                status = statuses.get(kind, "UNKNOWN")

                # PRESENT and UNKNOWN never create violation candidates.
                if status != "ABSENT":
                    continue

                evidence = evidence_by_kind.get(kind)

                # Absence must be explicitly validated upstream.
                if not isinstance(evidence, dict):
                    continue
                if evidence.get("validated_absence") is not True:
                    continue

                confidence = evidence.get("confidence")
                if (
                    isinstance(confidence, bool)
                    or not isinstance(confidence, (int, float))
                    or not math.isfinite(confidence)
                    or not 0.0 <= confidence <= 1.0
                ):
                    continue

                candidate = CandidateEvent(
                    event_key=f"{video_id}:{event_type}:{track_id}",
                    video_id=video_id,
                    event_type=event_type,
                    timestamp_sec=timestamp_sec,
                    track_id=track_id,
                    confidence=float(confidence),
                    evidence_frame_index=frame_index,
                    factors={
                        "ppe_type": kind,
                        "ppe_status": "ABSENT",
                        "absence_validation": "EXPLICIT_UPSTREAM_VALIDATION",
                        "absence_evidence": dict(evidence),
                        "source": "PPEViolationEngine",
                    },
                )
                candidates.append(candidate)

        return candidates
