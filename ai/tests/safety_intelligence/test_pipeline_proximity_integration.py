"""Integration tests for configured machinery-danger zones in the pipeline."""

import pytest

from safety_intelligence.pipeline import SafetyIntelligencePipeline
from safety_intelligence.schemas import CandidateEvent, Zone
from safety_intelligence.temporal_engine import EventThreshold, TemporalConfig


MACHINE_POLYGON = ((0.2, 0.2), (0.8, 0.2), (0.8, 0.8), (0.2, 0.8))
RESTRICTED_POLYGON = ((0.1, 0.1), (0.9, 0.1), (0.9, 0.9), (0.1, 0.9))


def make_pipeline():
    return SafetyIntelligencePipeline(
        temporal_config=TemporalConfig(
            default_threshold=EventThreshold(
                min_duration_sec=1.0, min_observations=3, min_confidence=0.5
            ),
            max_gap_sec=0.75,
            cooldown_sec=2.0,
        )
    )


def process_three_frames(pipeline, zones, tracks=(17,)):
    incidents = []
    for frame_index, timestamp in enumerate((0.0, 0.5, 1.0)):
        people = [
            {"track_id": track_id, "bbox_xyxy": [400, 200, 600, 600], "confidence": 0.95}
            for track_id in tracks
        ]
        incidents.extend(
            pipeline.process_frame(
                video_id="VID_MACHINE",
                timestamp_sec=timestamp,
                frame_index=frame_index,
                frame_width=1000,
                frame_height=1000,
                person_detections=people,
                zones=zones,
            )
        )
    return incidents


def test_pipeline_confirms_machine_proximity_incident_from_configured_zone():
    machine_zone = Zone(
        "MACHINE_CRANE_01", "Crane danger area", MACHINE_POLYGON,
        "MACHINERY_DANGER", "HIGH",
    )
    pipeline = make_pipeline()
    incidents = process_three_frames(pipeline, [machine_zone])
    assert len(incidents) == 1
    incident = incidents[0]
    assert incident["event_type"] == "UNSAFE_PROXIMITY"
    assert incident["track_id"] == 17
    assert incident["zone_id"] == "MACHINE_CRANE_01"
    assert incident["severity"] == "HIGH"
    assert incident["factors"]["equipment_id"] == "CRANE_01"
    assert incident["factors"]["measurement_basis"] == "CONFIGURED_IMAGE_SPACE_POLYGON"


def test_pipeline_can_emit_restricted_zone_and_machine_proximity_separately():
    zones = [
        Zone("ZONE_RESTRICTED_A", "Restricted work area", RESTRICTED_POLYGON, "RESTRICTED", "HIGH"),
        Zone("MACHINE_CRANE_01", "Crane danger area", MACHINE_POLYGON, "MACHINERY_DANGER", "HIGH"),
    ]
    incidents = process_three_frames(make_pipeline(), zones)
    assert {incident["event_type"] for incident in incidents} == {
        "RESTRICTED_ZONE_INTRUSION", "UNSAFE_PROXIMITY"
    }
    assert len(incidents) == 2


def test_pipeline_keeps_machine_proximity_occurrences_separate_by_worker():
    machine_zone = Zone(
        "MACHINE_CRANE_01", "Crane danger area", MACHINE_POLYGON,
        "MACHINERY_DANGER", "HIGH",
    )
    incidents = process_three_frames(make_pipeline(), [machine_zone], tracks=(17, 22))
    assert len(incidents) == 2
    assert {incident["track_id"] for incident in incidents} == {17, 22}


def test_pipeline_does_not_generate_proximity_for_worker_outside_machine_zone():
    machine_zone = Zone(
        "MACHINE_CRANE_01", "Crane danger area", MACHINE_POLYGON,
        "MACHINERY_DANGER", "HIGH",
    )
    pipeline = make_pipeline()
    for frame_index, timestamp in enumerate((0.0, 0.5, 1.0)):
        pipeline.process_frame(
            video_id="VID_MACHINE", timestamp_sec=timestamp, frame_index=frame_index,
            frame_width=1000, frame_height=1000,
            person_detections=[{"track_id": 17, "bbox_xyxy": [0, 0, 100, 100], "confidence": 0.95}],
            zones=[machine_zone],
        )
    result = pipeline.finalize(final_timestamp_sec=1.1, coverage_verified=True)
    assert result["incidents"] == []


def test_pipeline_rejects_additional_candidate_from_different_video():
    pipeline = make_pipeline()
    candidate = CandidateEvent(
        event_key="OTHER|NO_VEST|1", video_id="OTHER", event_type="NO_VEST",
        timestamp_sec=0.0, track_id=1,
    )
    with pytest.raises(ValueError, match="video_id must match"):
        pipeline.process_frame(
            video_id="VID_MACHINE", timestamp_sec=0.0, frame_index=0,
            frame_width=1000, frame_height=1000, person_detections=[], zones=[],
            additional_candidates=[candidate],
        )
