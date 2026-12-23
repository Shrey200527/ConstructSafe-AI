"""Worker-to-configured-machinery-hazard-region analysis.

This evaluates configured image-space polygons. It does not detect machines,
calculate physical distances, or infer real-world separation in metres.
"""

from __future__ import annotations

from collections.abc import Sequence

from .geometry import bbox_footpoint_normalized, point_polygon_relation
from .schemas import CandidateEvent, Zone


class ProximityEngine:
    def evaluate_worker(
        self,
        *,
        video_id: str,
        timestamp_sec: float,
        frame_index: int,
        track_id: int | str,
        bbox_xyxy: Sequence[float],
        frame_width: int,
        frame_height: int,
        danger_zones: Sequence[Zone],
        detection_confidence: float = 1.0,
    ) -> list[CandidateEvent]:
        point = bbox_footpoint_normalized(bbox_xyxy, frame_width, frame_height)
        candidates: list[CandidateEvent] = []
        for zone in danger_zones:
            if zone.zone_type.upper() != "MACHINERY_DANGER":
                continue
            relation = point_polygon_relation(point, zone.polygon)
            if relation != "INSIDE":
                continue
            equipment_id = (
                zone.zone_id.removeprefix("MACHINE_")
                if zone.zone_id.startswith("MACHINE_") else zone.zone_id
            )
            candidates.append(
                CandidateEvent(
                    event_key=f"{video_id}|UNSAFE_PROXIMITY|{track_id}|{zone.zone_id}",
                    video_id=video_id,
                    event_type="UNSAFE_PROXIMITY",
                    timestamp_sec=timestamp_sec,
                    track_id=track_id,
                    zone_id=zone.zone_id,
                    confidence=detection_confidence,
                    evidence_frame_index=frame_index,
                    factors={
                        "equipment_id": equipment_id,
                        "zone_name": zone.name,
                        "hazard_level": zone.criticality,
                        "reference_point_normalized": point,
                        "zone_relation": relation,
                        "measurement_basis": "CONFIGURED_IMAGE_SPACE_POLYGON",
                    },
                )
            )
        return candidates
