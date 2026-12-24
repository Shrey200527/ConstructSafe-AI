import json
from pathlib import Path

import pytest

from safety_intelligence.real_detection_workflow import process_detection_export

REPO_ROOT = Path(__file__).resolve().parents[3]
SAMPLE_DIR = REPO_ROOT / "ai" / "samples"


def v1_payload():
    return {
        "schema_version": "1.0",
        "video_id": "V1_WORKFLOW_TEST",
        "video_metadata": {
            "source_fps": 30.0,
            "width": 480,
            "height": 854,
            "duration_sec": 1.0,
            "decoded_frames": 30,
            "frame_stride": 3,
            "sampled_frames": 2,
            "timestamp_basis": "frame_index/source_fps",
        },
        "model": {"name": "test-model", "version": "test"},
        "frames": [
            {
                "frame_index": 0,
                "timestamp_sec": 0.0,
                "detections": [
                    {
                        "class_name": "person",
                        "bbox_xyxy": [100, 100, 200, 400],
                        "confidence": 0.95,
                        "track_id": 41,
                    },
                    {
                        "class_name": "helmet",
                        "bbox_xyxy": [130, 105, 170, 145],
                        "confidence": 0.90,
                        "track_id": None,
                    },
                    {
                        "class_name": "vest",
                        "bbox_xyxy": [120, 190, 180, 320],
                        "confidence": 0.88,
                        "track_id": None,
                    },
                ],
            },
            {
                "frame_index": 3,
                "timestamp_sec": 0.1,
                "detections": [
                    {
                        "class_name": "person",
                        "bbox_xyxy": [101, 100, 201, 400],
                        "confidence": 0.94,
                        "track_id": 41,
                    }
                ],
            },
        ],
    }


def test_v1_workflow_derives_dimensions_and_preserves_tracking():
    result = process_detection_export(v1_payload())
    assert result["video_id"] == "V1_WORKFLOW_TEST"
    assert result["frame_width"] == 480
    assert result["frame_height"] == 854
    assert result["tracking_available"] is True
    assert result["ppe_observation_summary"]["people_observed"] == 2
    assert result["ppe_observation_summary"]["helmet_present"] == 1
    assert result["ppe_observation_summary"]["vest_present"] == 1
    assert result["ppe_observation_summary"]["helmet_unknown"] == 1
    assert result["assessment"]["safety_score"]["status"] == "INSUFFICIENT_COVERAGE"
    assert result["assessment"]["safety_score"]["score"] is None


def test_v1_workflow_rejects_dimension_mismatch():
    with pytest.raises(ValueError, match="does not match video metadata"):
        process_detection_export(v1_payload(), frame_width=640, frame_height=854)


def test_v1_workflow_runs_member1_sample_exports_when_present():
    paths = [
        SAMPLE_DIR / "sample_detections_v1_constructelligence.json",
        SAMPLE_DIR / "sample_detections_testing_video2.json",
    ]
    existing = [path for path in paths if path.exists()]
    assert existing, "Expected at least one Member 1 V1 sample export"
    for path in existing:
        payload = json.loads(path.read_text(encoding="utf-8"))
        result = process_detection_export(payload)
        assert result["frame_count"] == len(payload["frames"])
        assert result["frame_width"] == payload["video_metadata"]["width"]
        assert result["frame_height"] == payload["video_metadata"]["height"]
        assert result["assessment"]["safety_score"]["score"] is None
        assert result["assessment"]["safety_score"]["status"] == "INSUFFICIENT_COVERAGE"
