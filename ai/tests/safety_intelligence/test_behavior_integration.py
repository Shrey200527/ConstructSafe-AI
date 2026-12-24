
import json

import pytest

from safety_intelligence.pipeline import SafetyIntelligencePipeline
from safety_intelligence.real_detection_workflow import process_detection_export
from safety_intelligence.schemas import Zone


def pose_observation():
    return {
        "track_id": 17,
        "event_type": "FALL_LIKE_EVENT",
        "confidence": 0.91,
        "pose_model": "test-pose-model",
        "evidence": {
            "posture_label": "horizontal",
            "keypoint_evidence": ["torso_orientation"],
        },
    }


def test_pipeline_confirms_pose_evidence_over_multiple_frames():
    pipeline = SafetyIntelligencePipeline()
    incidents = []

    for index, timestamp in enumerate((0.0, 0.5, 1.0)):
        incidents.extend(
            pipeline.process_frame(
                video_id="POSE_TEST",
                timestamp_sec=timestamp,
                frame_index=index,
                frame_width=640,
                frame_height=480,
                person_detections=[],
                zones=[],
                behavior_observations=[pose_observation()],
            )
        )

    assert len(incidents) == 1
    assert incidents[0]["event_type"] == "FALL_LIKE_EVENT"
    assert incidents[0]["track_id"] == 17
    assert incidents[0]["factors"]["evidence_source"] == "UPSTREAM_POSE_ANALYSIS"


def test_pipeline_does_not_infer_behavior_without_pose_observations():
    pipeline = SafetyIntelligencePipeline()

    for index, timestamp in enumerate((0.0, 0.5, 1.0)):
        pipeline.process_frame(
            video_id="NO_POSE_TEST",
            timestamp_sec=timestamp,
            frame_index=index,
            frame_width=640,
            frame_height=480,
            person_detections=[
                {
                    "track_id": 17,
                    "bbox_xyxy": [100, 100, 200, 400],
                    "confidence": 0.95,
                }
            ],
            zones=[],
        )

    result = pipeline.finalize(final_timestamp_sec=1.0)
    assert not result["incidents"]


def test_workflow_accepts_pose_observations_by_frame():
    payload = {
        "schema_version": "1.0",
        "video_id": "WORKFLOW_POSE_TEST",
        "video_metadata": {
            "source_fps": 2.0,
            "width": 640,
            "height": 480,
            "duration_sec": 1.5,
            "decoded_frames": 3,
            "frame_stride": 1,
            "sampled_frames": 3,
            "timestamp_basis": "frame_index/source_fps",
        },
        "model": {"name": "test", "version": "1"},
        "frames": [
            {
                "frame_index": i,
                "timestamp_sec": i * 0.5,
                "detections": [
                    {
                        "class_name": "person",
                        "bbox_xyxy": [100, 100, 200, 400],
                        "confidence": 0.95,
                        "track_id": 17,
                    }
                ],
            }
            for i in range(3)
        ],
    }

    pose_by_frame = {i: [pose_observation()] for i in range(3)}

    result = process_detection_export(
        payload,
        behavior_observations_by_frame=pose_by_frame,
    )

    assert result["behavior_analysis_status"] == "POSE_OBSERVATIONS_SUPPLIED"
    assert any(
        incident["event_type"] == "FALL_LIKE_EVENT"
        for incident in result["assessment"]["incidents"]
    )


def test_workflow_marks_pose_analysis_unavailable_when_not_supplied():
    payload = {
        "schema_version": "1.0",
        "video_id": "NO_POSE_WORKFLOW",
        "video_metadata": {
            "width": 640,
            "height": 480,
            "source_fps": 30.0,
        },
        "model": {"name": "test", "version": "1"},
        "frames": [
            {"frame_index": 0, "timestamp_sec": 0.0, "detections": []}
        ],
    }

    result = process_detection_export(payload)

    assert result["behavior_analysis_status"] == "NOT_AVAILABLE"


def test_workflow_rejects_zones_and_zone_config_together(tmp_path):
    config = {
        "schema_version": "1.0",
        "site_id": "TEST_SITE",
        "zones": [
            {
                "zone_id": "Z1",
                "name": "Restricted area",
                "zone_type": "RESTRICTED",
                "criticality": "HIGH",
                "polygon": [
                    [0.1, 0.1],
                    [0.9, 0.1],
                    [0.9, 0.9],
                    [0.1, 0.9],
                ],
            }
        ],
    }

    path = tmp_path / "zones.json"
    path.write_text(json.dumps(config), encoding="utf-8")

    payload = {
        "schema_version": "1.0",
        "video_id": "ZONE_TEST",
        "video_metadata": {
            "width": 640,
            "height": 480,
            "source_fps": 30.0,
        },
        "model": {"name": "test", "version": "1"},
        "frames": [
            {"frame_index": 0, "timestamp_sec": 0.0, "detections": []}
        ],
    }

    zone = Zone(
        zone_id="Z2",
        name="Other zone",
        polygon=((0.1, 0.1), (0.9, 0.1), (0.9, 0.9)),
    )

    with pytest.raises(
        ValueError,
        match="either zones or zone_config_path",
    ):
        process_detection_export(
            payload,
            zones=[zone],
            zone_config_path=path,
        )


def test_workflow_loads_zone_config(tmp_path):
    config = {
        "schema_version": "1.0",
        "site_id": "TEST_SITE",
        "zones": [
            {
                "zone_id": "Z1",
                "name": "Restricted area",
                "zone_type": "RESTRICTED",
                "criticality": "HIGH",
                "polygon": [
                    [0.1, 0.1],
                    [0.9, 0.1],
                    [0.9, 0.9],
                    [0.1, 0.9],
                ],
            }
        ],
    }

    path = tmp_path / "zones.json"
    path.write_text(json.dumps(config), encoding="utf-8")

    payload = {
        "schema_version": "1.0",
        "video_id": "ZONE_CONFIG_TEST",
        "video_metadata": {
            "width": 640,
            "height": 480,
            "source_fps": 30.0,
        },
        "model": {"name": "test", "version": "1"},
        "frames": [
            {"frame_index": 0, "timestamp_sec": 0.0, "detections": []}
        ],
    }

    result = process_detection_export(
        payload,
        zone_config_path=path,
    )

    assert result["video_id"] == "ZONE_CONFIG_TEST"
    assert not any(
        "without configured zones" in item
        for item in result["limitations"]
    )
