
"""End-to-end workflow for Member 1 detection exports.

Normalizes detections, associates PPE with people, and feeds the
SafetyIntelligencePipeline. Missing PPE detections remain UNKNOWN.
"""
from __future__ import annotations

from typing import Any, Sequence

from .detection_adapter import load_detection_export
from .ppe_association import associate_frame_ppe
from .pipeline import SafetyIntelligencePipeline
from .schemas import Zone


def process_detection_export(
    payload: dict[str, Any],
    *,
    frame_width: int,
    frame_height: int,
    zones: Sequence[Zone] = (),
    pipeline: SafetyIntelligencePipeline | None = None,
) -> dict[str, Any]:
    """Process a normalized detection export through safety intelligence."""

    if not isinstance(frame_width, int) or frame_width <= 0:
        raise ValueError("frame_width must be a positive integer")
    if not isinstance(frame_height, int) or frame_height <= 0:
        raise ValueError("frame_height must be a positive integer")

    export = load_detection_export(payload)
    active_pipeline = pipeline or SafetyIntelligencePipeline()

    frame_reports = []
    all_observations = []

    for frame in export["frames"]:
        detections = frame["detections"]

        # Associate helmet and vest detections with people in this frame.
        observations = associate_frame_ppe(detections)
        all_observations.extend(observations)

        # The pipeline consumes person detections separately.
        people = [
            {
                "track_id": item.get("track_id"),
                "bbox_xyxy": item["bbox_xyxy"],
                "confidence": item["confidence"],
            }
            for item in detections
            if item["class_normalized"] == "person"
        ]

        new_incidents = active_pipeline.process_frame(
            video_id=export["video_id"],
            timestamp_sec=frame["timestamp_sec"],
            frame_index=frame["frame_index"],
            frame_width=frame_width,
            frame_height=frame_height,
            person_detections=people,
            zones=zones,
            ppe_observations=observations,
        )

        frame_reports.append(
            {
                "frame_index": frame["frame_index"],
                "timestamp_sec": frame["timestamp_sec"],
                "person_count": len(people),
                "ppe_observations": observations,
                "new_incidents": new_incidents,
            }
        )

    final_timestamp = export["frames"][-1]["timestamp_sec"]

    assessment = active_pipeline.finalize(
        final_timestamp_sec=final_timestamp,
        coverage_verified=False,
        assessment_scope="video",
        scope_id=export["video_id"],
    )

    return {
        "video_id": export["video_id"],
        "source_video": export["source_video"],
        "bbox_format": export["bbox_format"],
        "frame_count": len(frame_reports),
        "frame_width": frame_width,
        "frame_height": frame_height,
        "tracking_available": any(
            observation.get("track_id") is not None
            for observation in all_observations
        ),
        "ppe_observation_summary": {
            "people_observed": len(all_observations),
            "helmet_present": sum(
                item["ppe_status"]["helmet"] == "PRESENT"
                for item in all_observations
            ),
            "helmet_unknown": sum(
                item["ppe_status"]["helmet"] == "UNKNOWN"
                for item in all_observations
            ),
            "vest_present": sum(
                item["ppe_status"]["vest"] == "PRESENT"
                for item in all_observations
            ),
            "vest_unknown": sum(
                item["ppe_status"]["vest"] == "UNKNOWN"
                for item in all_observations
            ),
        },
        "frames": frame_reports,
        "assessment": assessment,
        "limitations": [
            "Missing PPE detections are classified as UNKNOWN, not ABSENT.",
            "No PPE violation is generated without explicitly validated absence evidence.",
            "Frame-local PPE association does not establish persistent worker identity.",
            "Safety score and risk assessment are not verified because coverage_verified is false.",
            "No zone or machinery proximity assessment is possible without configured zones.",
        ],
    }
