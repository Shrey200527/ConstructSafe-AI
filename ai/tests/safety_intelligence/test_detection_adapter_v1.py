import json
from pathlib import Path

import pytest

from safety_intelligence.detection_adapter import load_detection_export

REPO_ROOT = Path(__file__).resolve().parents[3]
SAMPLE_DIR = REPO_ROOT / "ai" / "samples"


def v1_payload():
    return {
        "schema_version": "1.0",
        "video_id": "V1_TEST",
        "video_metadata": {
            "source_fps": 30.0,
            "width": 480,
            "height": 854,
            "duration_sec": 12.0,
            "decoded_frames": 360,
            "frame_stride": 3,
            "sampled_frames": 120,
            "timestamp_basis": "frame_index/source_fps",
        },
        "model": {"name": "test-model", "version": "sha256:test"},
        "frames": [
            {
                "frame_index": 0,
                "timestamp_sec": 0.0,
                "detections": [
                    {
                        "class_id": 0,
                        "class_name": "person",
                        "bbox_xyxy": [10.0, 20.0, 100.0, 300.0],
                        "confidence": 0.95,
                        "track_id": 17,
                    },
                    {
                        "class_id": 1,
                        "class_name": "helmet",
                        "bbox_xyxy": [20.0, 22.0, 50.0, 55.0],
                        "confidence": 0.91,
                        "track_id": None,
                    },
                ],
            }
        ],
    }


def test_v1_export_normalizes_class_name_and_dimensions():
    result = load_detection_export(v1_payload())
    assert result["frame_width"] == 480
    assert result["frame_height"] == 854
    assert result["bbox_format"] == "xyxy_pixels"
    detections = result["frames"][0]["detections"]
    assert detections[0]["class_normalized"] == "person"
    assert detections[0]["track_id"] == 17
    assert detections[1]["class_normalized"] == "helmet"
    assert detections[1]["track_id"] is None


def test_real_member1_v1_exports_validate_when_present():
    paths = [
        SAMPLE_DIR / "sample_detections_v1_constructelligence.json",
        SAMPLE_DIR / "sample_detections_testing_video2.json",
    ]
    existing = [path for path in paths if path.exists()]
    assert existing, "Expected at least one Member 1 V1 sample export"
    for path in existing:
        payload = json.loads(path.read_text(encoding="utf-8"))
        result = load_detection_export(payload)
        assert result["frame_width"] == payload["video_metadata"]["width"]
        assert result["frame_height"] == payload["video_metadata"]["height"]
        assert result["frames"]


def test_rejects_unsupported_v1_version():
    payload = v1_payload()
    payload["schema_version"] = "2.0"
    with pytest.raises(ValueError, match="Unsupported detection schema_version"):
        load_detection_export(payload)


def test_rejects_v1_bbox_outside_frame():
    payload = v1_payload()
    payload["frames"][0]["detections"][0]["bbox_xyxy"] = [10, 20, 481, 300]
    with pytest.raises(ValueError, match="exceed frame bounds"):
        load_detection_export(payload)


def test_rejects_invalid_track_id():
    payload = v1_payload()
    payload["frames"][0]["detections"][0]["track_id"] = -1
    with pytest.raises(ValueError, match="track_id cannot be negative"):
        load_detection_export(payload)
