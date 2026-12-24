"""Video-to-detections pipeline for ConstructSafe V1."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from types import SimpleNamespace

import cv2
import numpy as np
import yaml
from ultralytics import YOLO
from ultralytics.trackers.byte_tracker import BYTETracker
from ultralytics.utils import ROOT

CLASS_NAMES = ("person", "helmet", "vest")
ALIASES = {"person": 0, "hardhat": 1, "helmet": 1, "safety_vest": 2, "vest": 2}
COLORS = ((245, 165, 40), (30, 200, 245), (70, 225, 110))
_VIDEO_JOB_LOCK = Lock()


def tracker_config_for_sampling(defaults, source_fps, stride):
    """Express the nominal 30 FPS lost-track buffer in sampled frames."""
    if not math.isfinite(source_fps) or source_fps <= 0 or stride < 1:
        raise ValueError("Source FPS and frame stride must be positive.")
    args = dict(defaults)
    args["track_buffer"] = max(1, round(defaults["track_buffer"] * source_fps / (30 * stride)))
    return SimpleNamespace(**args)


def source_class_map(names):
    """Translate checkpoint labels into stable schema class IDs."""
    entries = names.items() if isinstance(names, dict) else enumerate(names)
    mapped = {}
    for index, name in entries:
        label = name.strip().lower().replace("-", "_").replace(" ", "_")
        if label in ALIASES:
            mapped[int(index)] = ALIASES[label]
    missing = set(range(len(CLASS_NAMES))) - set(mapped.values())
    if missing:
        raise ValueError(f"Checkpoint lacks required classes: {[CLASS_NAMES[i] for i in sorted(missing)]}")
    return mapped


def frame_detections(result, tracker, class_map, confidence, width, height):
    boxes = result.boxes.cpu().numpy()
    source_classes = boxes.cls.astype(int)
    person_indices = np.flatnonzero(np.isin(
        source_classes, [index for index, target in class_map.items() if target == 0]
    ))
    tracks = tracker.update(boxes[person_indices], result.orig_img)
    person_track_ids = {
        int(person_indices[int(track[-1])]): int(track[4]) for track in tracks
    }
    detections = []
    for index, (source_id, score, coordinates) in enumerate(
        zip(source_classes, boxes.conf, boxes.xyxy)
    ):
        if source_id not in class_map or score < confidence:
            continue
        class_id = class_map[source_id]
        bounds = np.clip(coordinates, [0, 0, 0, 0], [width, height, width, height])
        detections.append({
            "class_id": class_id,
            "class_name": CLASS_NAMES[class_id],
            "bbox_xyxy": [round(float(value), 2) for value in bounds],
            "confidence": round(float(score), 5),
            "track_id": person_track_ids.get(index),
        })
    return detections


def annotate(frame, detections):
    for item in detections:
        left, top, right, bottom = (int(value) for value in item["bbox_xyxy"])
        color = COLORS[item["class_id"]]
        suffix = f" #{item['track_id']}" if item["track_id"] is not None else ""
        label = f"{item['class_name']}{suffix} {item['confidence']:.2f}"
        cv2.rectangle(frame, (left, top), (right, bottom), color, 2)
        cv2.putText(frame, label, (left, max(15, top - 6)), cv2.FONT_HERSHEY_SIMPLEX,
                    0.55, color, 2, cv2.LINE_AA)
    return frame


def process_video(video_path, output_dir, config):
    """Process one video and return the paths to the JSON, MP4 and sample frames."""
    # ByteTrack resets its shared ID allocator when a tracker is created.
    with _VIDEO_JOB_LOCK:
        return _process_video(video_path, output_dir, config)


def _process_video(video_path, output_dir, config):
    video_path = Path(video_path).expanduser().resolve()
    output_dir = Path(output_dir).expanduser().resolve()
    if not video_path.is_file():
        raise FileNotFoundError(f"Video not found: {video_path}")

    weights = Path(config["weights"]).expanduser().resolve()
    if not weights.is_file():
        raise FileNotFoundError(f"PPE checkpoint not found: {weights}")

    stride = int(config.get("frame_stride", 1))
    confidence = float(config.get("confidence", 0.25))
    image_size = int(config.get("image_size", 640))
    if stride < 1 or image_size < 1 or not 0 < confidence <= 1:
        raise ValueError("Use positive frame_stride and image_size and confidence in (0, 1].")

    output_dir.mkdir(parents=True, exist_ok=True)
    names = ("detections.json", "annotated.mp4", "sample_frames")
    for name in names:
        if (output_dir / name).exists():
            raise FileExistsError(f"Choose an output directory without existing pipeline outputs: {output_dir / name}")

    capture = cv2.VideoCapture(str(video_path))
    writer = None
    try:
        fps = capture.get(cv2.CAP_PROP_FPS)
        if not capture.isOpened() or not math.isfinite(fps) or fps <= 0:
            raise ValueError(f"Video cannot be opened or has no valid source FPS: {video_path}")

        model = YOLO(str(weights), task="detect")
        class_map = source_class_map(model.names)
        tracker_args = yaml.safe_load((ROOT / "cfg/trackers/bytetrack.yaml").read_text(encoding="utf-8"))
        tracker = BYTETracker(tracker_config_for_sampling(tracker_args, fps, stride))
        device = config.get("device")
        total = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
        sample_count = max(1, (total + stride - 1) // stride)
        preview_positions = set(np.linspace(0, sample_count - 1, min(6, sample_count), dtype=int))

        with TemporaryDirectory(dir=output_dir) as staging:
            staged = Path(staging)
            frames_dir = staged / "sample_frames"
            frames_dir.mkdir()
            frame_records = []
            decoded = 0

            try:
                while True:
                    ok, frame = capture.read()
                    if not ok:
                        break
                    frame_index = decoded
                    decoded += 1
                    if frame_index % stride:
                        continue

                    if writer is None:
                        height, width = frame.shape[:2]
                        writer = cv2.VideoWriter(
                            str(staged / "annotated.mp4"), cv2.VideoWriter_fourcc(*"mp4v"),
                            fps / stride, (width, height),
                        )
                        if not writer.isOpened():
                            raise RuntimeError("Could not create annotated MP4 with the installed OpenCV codecs.")
                    elif frame.shape[:2] != (height, width):
                        raise ValueError(f"Frame dimensions changed at frame {frame_index}.")

                    try:
                        result = model.predict(
                            frame, imgsz=image_size, conf=min(confidence, tracker_args["track_low_thresh"]),
                            device=device, classes=list(class_map), verbose=False,
                        )[0]
                        detections = frame_detections(result, tracker, class_map, confidence, width, height)
                    except Exception as exc:
                        raise RuntimeError(f"Detection or tracking failed at source frame {frame_index}.") from exc

                    painted = annotate(frame, detections)
                    writer.write(painted)
                    if len(frame_records) in preview_positions:
                        preview = frames_dir / f"frame_{frame_index:06d}.jpg"
                        encoded, image_bytes = cv2.imencode(".jpg", painted)
                        if not encoded:
                            raise OSError(f"Could not encode sample frame: {preview}")
                        preview.write_bytes(image_bytes.tobytes())
                    frame_records.append({
                        "frame_index": frame_index,
                        "timestamp_sec": round(frame_index / fps, 6),
                        "detections": detections,
                    })
            finally:
                if writer is not None:
                    writer.release()

            if not frame_records:
                raise ValueError(f"Video contains no readable frames: {video_path}")
            if (staged / "annotated.mp4").stat().st_size == 0:
                raise OSError("Video encoder produced an empty annotated file.")

            payload = {
                "schema_version": "1.0",
                "video_id": config.get("video_id", video_path.stem),
                "video_metadata": {
                    "source_fps": round(fps, 6), "width": width, "height": height,
                    "duration_sec": round(decoded / fps, 6),
                    "decoded_frames": decoded, "frame_stride": stride,
                    "sampled_frames": len(frame_records), "timestamp_basis": "frame_index/source_fps",
                },
                "model": {
                    "name": config.get("model_name", weights.stem),
                    "version": config.get("model_version", weights.name),
                },
                "frames": frame_records,
            }
            (staged / "detections.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
            for name in names:
                (staged / name).rename(output_dir / name)
    finally:
        capture.release()

    return {name: output_dir / name for name in names}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video")
    parser.add_argument("output_dir")
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--weights", help="Override the checkpoint path from the configuration.")
    args = parser.parse_args()
    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    if args.weights:
        config["weights"] = args.weights
    if not config.get("weights"):
        parser.error("Provide --weights or set weights in the configuration.")
    for name, path in process_video(args.video, args.output_dir, config).items():
        print(f"{name}: {path}")


if __name__ == "__main__":
    main()

