"""Validation and normalization for Member 1 frame-level detection exports.

This adapter intentionally preserves missing track IDs as None. It does not
invent cross-frame identity or convert absent detections into PPE violations.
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
    "no-helmet": "no_helmet",
    "no-hardhat": "no_helmet",
    "no-vest": "no_vest",
    "no-safety vest": "no_vest",
}

def normalize_class_name(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Detection class must be a non-empty string")
    key = " ".join(value.strip().lower().replace("_", " ").split())
    return SUPPORTED_CLASSES.get(key, key.replace(" ", "_"))

def load_detection_export(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("Detection export must be a JSON object")
    required = {"video_id", "source_video", "bbox_format", "frames"}
    missing = required - payload.keys()
    if missing:
        raise ValueError(f"Missing top-level fields: {sorted(missing)}")
    if payload["bbox_format"] != "xyxy_pixels":
        raise ValueError("Only bbox_format='xyxy_pixels' is supported")
    if not isinstance(payload["frames"], list) or not payload["frames"]:
        raise ValueError("frames must be a non-empty list")
    frames=[]
    previous=-1.0
    for frame in payload["frames"]:
        if not isinstance(frame, dict):
            raise ValueError("Each frame must be an object")
        idx=frame.get("frame_index")
        ts=frame.get("timestamp_sec")
        if not isinstance(idx,int) or idx < 0:
            raise ValueError("frame_index must be a non-negative integer")
        if not isinstance(ts,(int,float)) or not math.isfinite(ts) or ts < previous:
            raise ValueError("timestamps must be finite, non-negative and ordered")
        previous=float(ts)
        detections=frame.get("detections")
        if not isinstance(detections,list):
            raise ValueError("Each frame must contain a detections list")
        normalized=[]
        for det in detections:
            if not isinstance(det,dict):
                raise ValueError("Detection entries must be objects")
            bbox=det.get("bbox_xyxy")
            if not isinstance(bbox,list) or len(bbox)!=4:
                raise ValueError("bbox_xyxy must be a four-value list")
            coords=[float(v) for v in bbox]
            if not all(math.isfinite(v) for v in coords) or coords[2] <= coords[0] or coords[3] <= coords[1]:
                raise ValueError("Detection bbox is invalid")
            conf=float(det.get("confidence",1.0))
            if not math.isfinite(conf) or not 0 <= conf <= 1:
                raise ValueError("Detection confidence must be in [0,1]")
            normalized.append({
                **det,
                "class_normalized": normalize_class_name(det.get("class")),
                "bbox_xyxy": coords,
                "confidence": conf,
                "track_id": det.get("track_id"),
            })
        frames.append({"frame_index":idx,"timestamp_sec":float(ts),"detections":normalized})
    return {**payload,"frames":frames}
