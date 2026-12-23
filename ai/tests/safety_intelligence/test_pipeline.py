from safety_intelligence.pipeline import SafetyIntelligencePipeline
from safety_intelligence.schemas import Zone
from safety_intelligence.temporal_engine import EventThreshold, TemporalConfig


def test_pipeline_confirms_zone_intrusion_and_returns_incident():
    polygon = ((0.1, 0.1), (0.9, 0.1), (0.9, 0.9), (0.1, 0.9))
    zone = Zone("ZONE_A", "Restricted", polygon, "RESTRICTED", "HIGH")
    pipeline = SafetyIntelligencePipeline(
        temporal_config=TemporalConfig(
            default_threshold=EventThreshold(min_duration_sec=1.0, min_observations=3),
            max_gap_sec=0.75,
            cooldown_sec=2.0,
        )
    )
    new = []
    for idx, timestamp in enumerate((0.0, 0.5, 1.0)):
        new.extend(pipeline.process_frame(
            video_id="VID_1", timestamp_sec=timestamp, frame_index=idx,
            frame_width=1000, frame_height=1000,
            person_detections=[{
                "track_id": 17,
                "bbox_xyxy": [400, 300, 600, 700],
                "confidence": 0.95,
            }],
            zones=[zone],
        ))
    assert len(new) == 1
    assert new[0]["event_type"] == "RESTRICTED_ZONE_INTRUSION"
    assert new[0]["severity"] == "HIGH"
    result = pipeline.finalize(final_timestamp_sec=1.2, coverage_verified=True)
    assert len(result["incidents"]) == 1
    assert result["safety_score"]["score"] is not None
