"""Restricted-zone candidate generation from tracked person detections."""

from __future__ import annotations

from collections.abc import Sequence

from .geometry import bbox_footpoint_normalized, point_polygon_relation
from .schemas import CandidateEvent, Zone


class ZoneEngine:
    """Generate candidate intrusion events; temporal confirmation is separate."""

    def evaluate_person(
        self,
        *,
        video_id: str,
        timestamp_sec: float,
        frame_index: int,
        bbox_xyxy: Sequence[float],
        frame_width: int,
        frame_height: int,
        track_id: int | str,
        zones: Sequence[Zone],
        detection_confidence: float = 1.0,
    ) -> tuple[list[CandidateEvent], dict[str, str]]:
        point = bbox_footpoint_normalized(bbox_xyxy, frame_width, frame_height)
        candidates: list[CandidateEvent] = []
        relations: dict[str, str] = {}

        for zone in zones:
            relation = point_polygon_relation(point, zone.polygon)
            relations[zone.zone_id] = relation
            # Boundary contact is reported, but is not automatically an intrusion.
            if relation != "INSIDE" or zone.zone_type.upper() != "RESTRICTED":
                continue

            event_key = f"{video_id}|RESTRICTED_ZONE_INTRUSION|{track_id}|{zone.zone_id}"
            candidates.append(
                CandidateEvent(
                    event_key=event_key,
                    video_id=video_id,
                    event_type="RESTRICTED_ZONE_INTRUSION",
                    timestamp_sec=timestamp_sec,
                    track_id=track_id,
                    zone_id=zone.zone_id,
                    confidence=detection_confidence,
                    evidence_frame_index=frame_index,
                    factors={
                        "zone_name": zone.name,
                        "zone_criticality": zone.criticality,
                        "reference_point_normalized": point,
                        "zone_relation": relation,
                    },
                )
            )

        return candidates, relations
