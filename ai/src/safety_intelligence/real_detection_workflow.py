"""End-to-end workflow for Member 1 detection exports.

Normalizes detections, associates PPE with people, and feeds the
SafetyIntelligencePipeline. Missing PPE detections remain UNKNOWN.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from .detection_adapter import load_detection_export
from .ppe_association import associate_frame_ppe
from .pipeline import SafetyIntelligencePipeline
from .schemas import Zone
from .zone_config import load_zones


def _resolve_dimension(
    supplied: int | None,
    metadata_value: int | None,
    field_name: str,
) -> int:
    if supplied is not None:
        if isinstance(supplied, bool) or not isinstance(supplied, int) or supplied <= 0:
            raise ValueError(f"{field_name} must be a positive integer")
        if metadata_value is not None and supplied != metadata_value:
            raise ValueError(
                f"{field_name} ({supplied}) does not match video metadata ({metadata_value})"
            )
        return supplied
    if metadata_value is None:
        raise ValueError(
            f"{field_name} is required for legacy exports without video dimensions"
        )
    return metadata_value


def process_detection_export(
    payload: dict[str, Any],
    *,
    frame_width: int | None = None,
    frame_height: int | None = None,
    zones: Sequence[Zone] = (),
    zone_config_path: str | Path | None = None,
    behavior_observations_by_frame: Mapping[
        int, Sequence[dict[str, Any]]
    ] | None = None,
    pipeline: SafetyIntelligencePipeline | None = None,
) -> dict[str, Any]:
    """Process V1 or legacy detection exports through safety intelligence.

    V1 exports derive frame dimensions from ``video_metadata``. Legacy exports
    retain compatibility and must receive explicit ``frame_width`` and
    ``frame_height`` arguments.
    """
    export = load_detection_export(payload)
    resolved_width = _resolve_dimension(
        frame_width, export.get("frame_width"), "frame_width"
    )
    resolved_height = _resolve_dimension(
        frame_height, export.get("frame_height"), "frame_height"
    )
    if zone_config_path is not None and zones:
        raise ValueError("Pass either zones or zone_config_path, not both")

    active_zones = (
        load_zones(zone_config_path)
        if zone_config_path is not None
        else zones
    )

    behavior_by_frame = behavior_observations_by_frame or {}

    active_pipeline = pipeline if pipeline is not None else SafetyIntelligencePipeline()

    frame_reports: list[dict[str, Any]] = []
    all_observations: list[dict[str, Any]] = []
    tracked_people_seen = False

    for frame in export["frames"]:
        pose_observations = behavior_by_frame.get(frame["frame_index"], ())
        detections = frame["detections"]
        observations = associate_frame_ppe(detections)
        all_observations.extend(observations)

        people = [
            {
                "track_id": item.get("track_id"),
                "bbox_xyxy": item["bbox_xyxy"],
                "confidence": item["confidence"],
            }
            for item in detections
            if item["class_normalized"] == "person"
        ]
        tracked_people_seen = tracked_people_seen or any(
            person.get("track_id") is not None for person in people
        )

        new_incidents = active_pipeline.process_frame(
            video_id=export["video_id"],
            timestamp_sec=frame["timestamp_sec"],
            frame_index=frame["frame_index"],
            frame_width=resolved_width,
            frame_height=resolved_height,
            person_detections=people,
            zones=active_zones,
            ppe_observations=observations,
            behavior_observations=pose_observations,
        )

        frame_reports.append({
            "frame_index": frame["frame_index"],
            "timestamp_sec": frame["timestamp_sec"],
            "person_count": len(people),
            "ppe_observations": observations,
            "new_incidents": new_incidents,
            "behavior_observation_count": len(pose_observations),
        })

    final_timestamp = export["frames"][-1]["timestamp_sec"]
    assessment = active_pipeline.finalize(
        final_timestamp_sec=final_timestamp,
        coverage_verified=False,
        assessment_scope="video",
        scope_id=export["video_id"],
    )

    summary = {
        "people_observed": len(all_observations),
        "helmet_present": sum(
            item["ppe_status"]["helmet"] == "PRESENT" for item in all_observations
        ),
        "helmet_unknown": sum(
            item["ppe_status"]["helmet"] == "UNKNOWN" for item in all_observations
        ),
        "vest_present": sum(
            item["ppe_status"]["vest"] == "PRESENT" for item in all_observations
        ),
        "vest_unknown": sum(
            item["ppe_status"]["vest"] == "UNKNOWN" for item in all_observations
        ),
    }

    limitations = [
        "Missing PPE detections are classified as UNKNOWN, not ABSENT.",
        "No PPE violation is generated without explicitly validated absence evidence.",
        "PPE-to-person association is frame-local; person track IDs link observations where available.",
        "Safety score and risk assessment remain unverified because coverage_verified is false.",
        "Behaviour events are not inferred from object detections; pose-derived observations must be supplied separately.",
    ]
    if not tracked_people_seen:
        limitations.append(
            "Persistent worker identity is unavailable because person track IDs are missing."
        )
    if not active_zones:
        limitations.append(
            "No zone intrusion or machinery proximity assessment is possible without configured zones."
        )

    return {
        "video_id": export["video_id"],
        "source_video": export.get("source_video"),
        "schema_version": export.get("schema_version"),
        "video_metadata": export.get("video_metadata"),
        "model": export.get("model"),
        "bbox_format": export["bbox_format"],
        "frame_count": len(frame_reports),
        "frame_width": resolved_width,
        "frame_height": resolved_height,
        "tracking_available": tracked_people_seen,
        "behavior_analysis_status": (
            "POSE_OBSERVATIONS_SUPPLIED"
            if any(behavior_by_frame.values())
            else "NOT_AVAILABLE"
        ),
        "ppe_observation_summary": summary,
        "frames": frame_reports,
        "assessment": assessment,
        "limitations": limitations,
    }
