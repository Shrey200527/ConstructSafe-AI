# Member 2 Safety Event Contract (Proposed for Team Agreement)

## Frame input from Member 1

Each sampled frame should include:

- `video_id`
- `frame_index` (non-negative integer)
- `timestamp_sec` (source-video timestamp, non-negative seconds)
- `frame_width`, `frame_height` (positive integers)
- `detections` containing `class_name`, `bbox_xyxy` in source-frame pixel coordinates and `confidence`
- Persistent `track_id` for person detections; PPE object `track_id` may be null unless the tracker explicitly associates it.

The current Member 2 pipeline expects its normalized person input as:

```python
{
    "track_id": 17,
    "bbox_xyxy": [400, 200, 600, 600],
    "confidence": 0.95
}
```

The actual class-name mapping and full JSON shape must be frozen jointly with Member 1 before PPE integration.

## Zone configuration input

Zones are passed to `SafetyIntelligencePipeline.process_frame(..., zones=...)` as `Zone` values. Both zone types may be provided in the same list:

- `RESTRICTED`: configured restricted-area polygon.
- `MACHINERY_DANGER`: configured image-space danger region associated with equipment.

Example machinery zone:

```python
Zone(
    zone_id="MACHINE_CRANE_01",
    name="Crane danger region",
    polygon=((0.2, 0.2), (0.8, 0.2), (0.8, 0.8), (0.2, 0.8)),
    zone_type="MACHINERY_DANGER",
    criticality="HIGH",
)
```

Polygons use normalized coordinates in `[0, 1]` relative to the original frame. The pipeline checks the bottom-centre reference point of the person bounding box. This is a configured image-space overlap rule; it is not a measurement in metres and is not itself machinery detection.

## Candidate event

A candidate is a frame-level contextual observation, not yet a persisted incident:

- `event_key`: stable grouping key for a continuous condition.
- `video_id`, `event_type`, `timestamp_sec`.
- `track_id`, optional `zone_id`.
- `confidence`, `evidence_frame_index`, `factors`.

Currently generated events include `RESTRICTED_ZONE_INTRUSION` and `UNSAFE_PROXIMITY`. Other candidate event types may be supplied after their owners' contracts are agreed.

## Confirmed incident payload from Member 2 to Member 3

- `incident_id` (temporary module-generated identifier; backend may assign canonical DB ID).
- `event_key` (unique occurrence key, not just the continuous grouping key).
- `video_id`, `event_type`, `track_id`, `zone_id`.
- `start_timestamp_sec`, `confirmed_timestamp_sec`, `duration_sec`.
- `severity`, `confidence`, `evidence_frame_index`, `explanation`, `factors`.
- Initial status is `OPEN` in the emitted payload; lifecycle and persistence belong to backend/application.

## Coordinate and time conventions

- AI detection boxes: `xyxy` pixel coordinates in the original frame.
- Zone polygons: normalized coordinates in `[0, 1]` relative to original frame width/height.
- Worker reference point: bottom-centre of the person box.
- Event timing: source-video timestamps in seconds, not an assumed FPS.
- Frames must be provided in non-decreasing timestamp order.

## Non-goals of this contract

This interface does not transfer ownership of YOLO, ByteTrack, database persistence, FastAPI endpoints, evidence file storage or React UI to Member 2. PPE absence must not be inferred simply from a missing object detection; visibility and occlusion must be represented and reviewed with Member 1.
