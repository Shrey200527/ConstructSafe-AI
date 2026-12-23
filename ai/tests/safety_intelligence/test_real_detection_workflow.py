
import pytest

from safety_intelligence.real_detection_workflow import (
    process_detection_export,
)


def sample_payload():
    return {
        "video_id": "TEST_VIDEO",
        "source_video": "test.mp4",
        "bbox_format": "xyxy_pixels",
        "frames": [
            {
                "frame_index": 0,
                "timestamp_sec": 0.0,
                "detections": [
                    {
                        "class": "person",
                        "bbox_xyxy": [100, 100, 200, 400],
                        "confidence": 0.95,
                    },
                    {
                        "class": "helmet",
                        "bbox_xyxy": [130, 105, 170, 145],
                        "confidence": 0.90,
                    },
                ],
            }
        ],
    }


def test_workflow_processes_detection_export():
    result = process_detection_export(
        sample_payload(),
        frame_width=480,
        frame_height=854,
    )

    assert result["video_id"] == "TEST_VIDEO"
    assert result["frame_count"] == 1
    assert result["ppe_observation_summary"]["people_observed"] == 1
    assert result["ppe_observation_summary"]["helmet_present"] == 1
    assert result["tracking_available"] is False


def test_missing_ppe_remains_unknown():
    result = process_detection_export(
        {
            **sample_payload(),
            "frames": [
                {
                    "frame_index": 0,
                    "timestamp_sec": 0.0,
                    "detections": [
                        {
                            "class": "person",
                            "bbox_xyxy": [100, 100, 200, 400],
                            "confidence": 0.95,
                        }
                    ],
                }
            ],
        },
        frame_width=480,
        frame_height=854,
    )

    summary = result["ppe_observation_summary"]

    assert summary["helmet_unknown"] == 1
    assert summary["vest_unknown"] == 1
    assert result["assessment"]["incidents"] == []


def test_workflow_withholds_unverified_safety_score():
    result = process_detection_export(
        sample_payload(),
        frame_width=480,
        frame_height=854,
    )

    assert (
        result["assessment"]["safety_score"]["status"]
        == "INSUFFICIENT_COVERAGE"
    )
    assert result["assessment"]["safety_score"]["score"] is None


def test_invalid_dimensions_are_rejected():
    with pytest.raises(ValueError):
        process_detection_export(
            sample_payload(),
            frame_width=0,
            frame_height=854,
        )
