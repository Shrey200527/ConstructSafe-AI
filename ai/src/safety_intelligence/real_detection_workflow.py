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


def evaluate_coverage(
    *,
    frame_count: int,
    ppe_summary: Mapping[str, int],
    active_zones: Sequence[Zone],
    behavior_observations_supplied: bool,
    tracking_available: bool,
) -> dict[str, Any]:
    """Evaluate PPE, restricted-zone, and behaviour coverage independently.

    Returns ``coverage_verified=True`` only when every required dimension has
    sufficient validated evidence. Missing PPE detections remain ``UNKNOWN`` and
    never count as verified absence evidence.
    """
    people_observed = int(ppe_summary.get("people_observed", 0))
    helmet_unknown = int(ppe_summary.get("helmet_unknown", 0))
    vest_unknown = int(ppe_summary.get("vest_unknown", 0))

    # 1. PPE coverage: requires frames, person observations, AND no unverified unknown gap.
    if frame_count <= 0:
        ppe_status = "INSUFFICIENT_COVERAGE"
        ppe_reason = "No frames were processed."
        ppe_verified = False
    elif people_observed <= 0:
        ppe_status = "INSUFFICIENT_COVERAGE"
        ppe_reason = "No valid person observations were recorded."
        ppe_verified = False
    elif helmet_unknown > 0 or vest_unknown > 0:
        ppe_status = "INSUFFICIENT_COVERAGE"
        ppe_reason = (
            f"Unverified PPE observations remain UNKNOWN "
            f"(helmet_unknown={helmet_unknown}, vest_unknown={vest_unknown}). "
            "Missing detections are never treated as absence."
        )
        ppe_verified = False
    else:
        ppe_status = "VERIFIED"
        ppe_reason = "All observed people have explicit helmet and vest evidence."
        ppe_verified = True

    # 2. Restricted-zone coverage: requires active valid polygons and person spatial observations.
    valid_zone_count = sum(
        1
        for zone in active_zones
        if isinstance(getattr(zone, "polygon", None), Sequence)
        and len(zone.polygon) >= 3
    )
    if valid_zone_count == 0:
        zone_status = "INSUFFICIENT_COVERAGE"
        zone_reason = "No active zones with valid polygon geometry are configured."
        zone_verified = False
    elif frame_count <= 0 or people_observed <= 0:
        zone_status = "INSUFFICIENT_COVERAGE"
        zone_reason = "No spatial person observations are available for zone evaluation."
        zone_verified = False
    else:
        zone_status = "VERIFIED"
        zone_reason = f"Zone analysis executed across {valid_zone_count} active zone(s)."
        zone_verified = True

    # 3. Behaviour coverage: requires explicit pose/behaviour observations; never inferred from PPE.
    if behavior_observations_supplied:
        behavior_status = "VERIFIED"
        behavior_reason = "Pose/behaviour observations were supplied."
        behavior_verified = True
    else:
        behavior_status = "NOT_AVAILABLE"
        behavior_reason = (
            "Pose/behaviour observations were not supplied; behaviour is never inferred from PPE detections."
        )
        behavior_verified = False

    overall_verified = ppe_verified and zone_verified and behavior_verified
    missing_dimensions = [
        name
        for name, ok in (
            ("ppe", ppe_verified),
            ("zone", zone_verified),
            ("behavior", behavior_verified),
        )
        if not ok
    ]

    return {
        "coverage_verified": overall_verified,
        "status": "VERIFIED" if overall_verified else "INSUFFICIENT_COVERAGE",
        "tracking_available": bool(tracking_available),
        "missing_dimensions": missing_dimensions,
        "dimensions": {
            "ppe": {
                "verified": ppe_verified,
                "status": ppe_status,
                "reason": ppe_reason,
                "frames_processed": frame_count,
                "people_observed": people_observed,
                "helmet_present": int(ppe_summary.get("helmet_present", 0)),
                "helmet_unknown": helmet_unknown,
                "vest_present": int(ppe_summary.get("vest_present", 0)),
                "vest_unknown": vest_unknown,
            },
            "zone": {
                "verified": zone_verified,
                "status": zone_status,
                "reason": zone_reason,
                "active_zone_count": len(active_zones),
                "valid_zone_count": valid_zone_count,
            },
            "behavior": {
                "verified": behavior_verified,
                "status": behavior_status,
                "reason": behavior_reason,
            },
        },
    }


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

    behavior_supplied = any(behavior_by_frame.values())
    coverage_details = evaluate_coverage(
        frame_count=len(frame_reports),
        ppe_summary=summary,
        active_zones=active_zones,
        behavior_observations_supplied=behavior_supplied,
        tracking_available=tracked_people_seen,
    )
    overall_coverage_verified = coverage_details["coverage_verified"]

    final_timestamp = export["frames"][-1]["timestamp_sec"]
    assessment = active_pipeline.finalize(
        final_timestamp_sec=final_timestamp,
        coverage_verified=overall_coverage_verified,
        assessment_scope="video",
        scope_id=export["video_id"],
    )

    limitations = [
        "Missing PPE detections are classified as UNKNOWN, not ABSENT.",
        "No PPE violation is generated without explicitly validated absence evidence.",
        "PPE-to-person association is frame-local; person track IDs link observations where available.",
        "Behaviour events are not inferred from object detections; pose-derived observations must be supplied separately.",
    ]
    if not overall_coverage_verified:
        limitations.append(
            "Safety score and risk assessment remain unverified (INSUFFICIENT_COVERAGE): "
            + ", ".join(coverage_details["missing_dimensions"])
            + "."
        )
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
            if behavior_supplied
            else "NOT_AVAILABLE"
        ),
        "coverage_verified": overall_coverage_verified,
        "coverage_details": coverage_details,
        "ppe_observation_summary": summary,
        "frames": frame_reports,
        "assessment": assessment,
        "limitations": limitations,
    }
