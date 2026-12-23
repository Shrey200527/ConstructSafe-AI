"""Smoke test with synthetic fixtures; not a real AI detection result."""

from __future__ import annotations

import json

from safety_intelligence.pipeline import SafetyIntelligencePipeline
from safety_intelligence.schemas import Zone
from safety_intelligence.temporal_engine import EventThreshold, TemporalConfig


def main() -> None:
    restricted_zone = Zone(
        zone_id="ZONE_A",
        name="Example Restricted Zone",
        polygon=((0.1, 0.1), (0.9, 0.1), (0.9, 0.9), (0.1, 0.9)),
        zone_type="RESTRICTED",
        criticality="HIGH",
    )
    pipeline = SafetyIntelligencePipeline(
        temporal_config=TemporalConfig(
            default_threshold=EventThreshold(
                min_duration_sec=1.0,
                min_observations=3,
                min_confidence=0.5,
            ),
            max_gap_sec=0.75,
            cooldown_sec=2.0,
        )
    )

    for frame_index, timestamp in enumerate((0.0, 0.5, 1.0)):
        new_incidents = pipeline.process_frame(
            video_id="SYNTHETIC_TEST_VIDEO",
            timestamp_sec=timestamp,
            frame_index=frame_index,
            frame_width=1000,
            frame_height=1000,
            person_detections=[{
                "track_id": 17,
                "bbox_xyxy": [400, 300, 600, 700],
                "confidence": 0.95,
            }],
            zones=[restricted_zone],
        )
        if new_incidents:
            print("New confirmed incidents:")
            print(json.dumps(new_incidents, indent=2))

    result = pipeline.finalize(
        final_timestamp_sec=1.1,
        coverage_verified=True,
        assessment_scope="video",
        scope_id="SYNTHETIC_TEST_VIDEO",
    )
    print("\nFinal synthetic test result:")
    print(json.dumps(result, indent=2))
    print("\nNOTE: This is a synthetic software test, not a model detection result.")


if __name__ == "__main__":
    main()
