from safety_intelligence.proximity_engine import ProximityEngine
from safety_intelligence.schemas import Zone


def test_worker_inside_machine_danger_polygon_generates_candidate():
    danger = Zone(
        zone_id="MACHINE_EXCAVATOR_01",
        name="Excavator danger region",
        polygon=((0.2, 0.2), (0.8, 0.2), (0.8, 0.8), (0.2, 0.8)),
        zone_type="MACHINERY_DANGER",
        criticality="HIGH",
    )
    candidates = ProximityEngine().evaluate_worker(
        video_id="VID_1", timestamp_sec=1.0, frame_index=30,
        track_id=17, bbox_xyxy=(400, 200, 600, 600),
        frame_width=1000, frame_height=1000,
        danger_zones=[danger], detection_confidence=0.95,
    )
    assert len(candidates) == 1
    assert candidates[0].event_type == "UNSAFE_PROXIMITY"
    assert candidates[0].factors["equipment_id"] == "EXCAVATOR_01"


def test_worker_outside_machine_danger_polygon_generates_no_candidate():
    danger = Zone(
        zone_id="MACHINE_EXCAVATOR_01",
        name="Excavator danger region",
        polygon=((0.2, 0.2), (0.8, 0.2), (0.8, 0.8), (0.2, 0.8)),
        zone_type="MACHINERY_DANGER",
        criticality="HIGH",
    )
    candidates = ProximityEngine().evaluate_worker(
        video_id="VID_1", timestamp_sec=1.0, frame_index=30,
        track_id=17, bbox_xyxy=(0, 0, 100, 100),
        frame_width=1000, frame_height=1000,
        danger_zones=[danger],
    )
    assert candidates == []
