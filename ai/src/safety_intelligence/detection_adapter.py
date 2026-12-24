"""Validation and normalization for Member 1 detection exports.

Supports the canonical V1 export (schema_version/video_metadata/model/class_name)
plus the legacy export (source_video/bbox_format/class) during migration.
Missing PPE detections remain UNKNOWN; this adapter never infers absence.
"""
from __future__ import annotations

import math
from typing import Any

SUPPORTED_CLASSES = {
    "person": "person",
    "helmet": "helmet",
    "hardhat": "helmet",
    "vest": "vest",
    "safety vest": "vest",
    "no helmet": "no_helmet",
    "no hardhat": "no_helmet",
    "no vest": "no_vest",
    "no safety vest": "no_vest",
}


def normalize_class_name(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Detection class must be a non-empty string")
    key = " ".join(value.strip().lower().replace("_", " ").replace("-", " ").split())
    return SUPPORTED_CLASSES.get(key, key.replace(" ", "_"))


def _positive_int(value: Any, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{field_name} must be a positive integer")
    return value


def _validate_track_id(value: Any) -> int | str | None:
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError("track_id must be an integer, non-empty string or null")
    if isinstance(value, int):
        if value < 0:
            raise ValueError("track_id cannot be negative")
        return value
    if isinstance(value, str) and value.strip():
        return value.strip()
    raise ValueError("track_id must be an integer, non-empty string or null")


def load_detection_export(payload: dict[str, Any]) -> dict[str, Any]:
    """Validate either canonical V1 or legacy Member 1 export.

    Returned data is normalized to include ``bbox_format``, ``frame_width`` and
    ``frame_height`` when the V1 metadata supplies dimensions. Each detection
    gets ``class_normalized`` while preserving its original fields.
    """
    if not isinstance(payload, dict):
        raise ValueError("Detection export must be a JSON object")

    is_v1 = "schema_version" in payload or "video_metadata" in payload
    frame_width: int | None = None
    frame_height: int | None = None

    if is_v1:
        required = {"schema_version", "video_id", "video_metadata", "model", "frames"}
        missing = required - payload.keys()
        if missing:
            raise ValueError(f"Missing V1 top-level fields: {sorted(missing)}")
        version = str(payload["schema_version"])
        if version != "1.0":
            raise ValueError(f"Unsupported detection schema_version: {version}")
        metadata = payload["video_metadata"]
        if not isinstance(metadata, dict):
            raise ValueError("video_metadata must be an object")
        frame_width = _positive_int(metadata.get("width"), "video_metadata.width")
        frame_height = _positive_int(metadata.get("height"), "video_metadata.height")
        source_fps = metadata.get("source_fps")
        if isinstance(source_fps, bool) or not isinstance(source_fps, (int, float)):
            raise ValueError("video_metadata.source_fps must be a positive number")
        if not math.isfinite(float(source_fps)) or float(source_fps) <= 0:
            raise ValueError("video_metadata.source_fps must be a positive number")
        bbox_format = "xyxy_pixels"
        source_video = metadata.get("source_video") or metadata.get("filename")
    else:
        required = {"video_id", "source_video", "bbox_format", "frames"}
        missing = required - payload.keys()
        if missing:
            raise ValueError(f"Missing top-level fields: {sorted(missing)}")
        bbox_format = payload["bbox_format"]
        if bbox_format != "xyxy_pixels":
            raise ValueError("Only bbox_format='xyxy_pixels' is supported")
        source_video = payload["source_video"]
        metadata = payload.get("video_metadata")
        if isinstance(metadata, dict):
            if metadata.get("width") is not None:
                frame_width = _positive_int(metadata["width"], "video_metadata.width")
            if metadata.get("height") is not None:
                frame_height = _positive_int(metadata["height"], "video_metadata.height")

    video_id = payload.get("video_id")
    if not isinstance(video_id, str) or not video_id.strip():
        raise ValueError("video_id must be a non-empty string")
    if not isinstance(payload.get("frames"), list) or not payload["frames"]:
        raise ValueError("frames must be a non-empty list")

    frames: list[dict[str, Any]] = []
    previous_timestamp = -1.0
    previous_frame_index = -1

    for frame in payload["frames"]:
        if not isinstance(frame, dict):
            raise ValueError("Each frame must be an object")
        idx = frame.get("frame_index")
        ts = frame.get("timestamp_sec")
        if isinstance(idx, bool) or not isinstance(idx, int) or idx < 0:
            raise ValueError("frame_index must be a non-negative integer")
        if idx <= previous_frame_index:
            raise ValueError("frame_index values must be strictly increasing")
        if isinstance(ts, bool) or not isinstance(ts, (int, float)):
            raise ValueError("timestamp_sec must be a finite, non-negative number")
        timestamp = float(ts)
        if not math.isfinite(timestamp) or timestamp < 0 or timestamp < previous_timestamp:
            raise ValueError("timestamps must be finite, non-negative and ordered")
        previous_timestamp = timestamp
        previous_frame_index = idx

        detections = frame.get("detections")
        if not isinstance(detections, list):
            raise ValueError("Each frame must contain a detections list")
        normalized: list[dict[str, Any]] = []
        for det in detections:
            if not isinstance(det, dict):
                raise ValueError("Detection entries must be objects")
            class_value = det.get("class_name", det.get("class"))
            class_normalized = normalize_class_name(class_value)

            bbox = det.get("bbox_xyxy")
            if not isinstance(bbox, (list, tuple)) or len(bbox) != 4:
                raise ValueError("bbox_xyxy must be a four-value list")
            try:
                coords = [float(value) for value in bbox]
            except (TypeError, ValueError) as exc:
                raise ValueError("bbox_xyxy coordinates must be numeric") from exc
            if not all(math.isfinite(value) for value in coords):
                raise ValueError("Detection bbox coordinates must be finite")
            if coords[2] <= coords[0] or coords[3] <= coords[1]:
                raise ValueError("Detection bbox is invalid")
            if frame_width is not None and (coords[0] < 0 or coords[2] > frame_width + 1e-3):
                raise ValueError("Detection bbox x coordinates exceed frame bounds")
            if frame_height is not None and (coords[1] < 0 or coords[3] > frame_height + 1e-3):
                raise ValueError("Detection bbox y coordinates exceed frame bounds")

            confidence_value = det.get("confidence", 1.0)
            if isinstance(confidence_value, bool):
                raise ValueError("Detection confidence must be in [0, 1]")
            try:
                confidence = float(confidence_value)
            except (TypeError, ValueError) as exc:
                raise ValueError("Detection confidence must be in [0, 1]") from exc
            if not math.isfinite(confidence) or not 0 <= confidence <= 1:
                raise ValueError("Detection confidence must be in [0, 1]")

            track_id = _validate_track_id(det.get("track_id"))
            normalized.append({
                **det,
                "class_normalized": class_normalized,
                "bbox_xyxy": coords,
                "confidence": confidence,
                "track_id": track_id,
            })

        frames.append({**frame, "frame_index": idx, "timestamp_sec": timestamp, "detections": normalized})

    normalized_export = {
        **payload,
        "source_video": source_video,
        "bbox_format": bbox_format,
        "frames": frames,
    }
    if frame_width is not None:
        normalized_export["frame_width"] = frame_width
    if frame_height is not None:
        normalized_export["frame_height"] = frame_height
    return normalized_export
