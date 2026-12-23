from safety_intelligence.geometry import bbox_footpoint_normalized, point_polygon_relation
from safety_intelligence.schemas import Zone
from safety_intelligence.zone_engine import ZoneEngine


POLYGON = ((0.2, 0.2), (0.8, 0.2), (0.8, 0.8), (0.2, 0.8))


def test_point_polygon_inside_outside_boundary():
    assert point_polygon_relation((0.5, 0.5), POLYGON) == "INSIDE"
    assert point_polygon_relation((0.1, 0.1), POLYGON) == "OUTSIDE"
    assert point_polygon_relation((0.2, 0.5), POLYGON) == "BOUNDARY"


def test_footpoint_is_bottom_center_normalized():
    point = bbox_footpoint_normalized((100, 100, 300, 500), 1000, 1000)
    assert point == (0.2, 0.5)


def test_zone_engine_generates_candidate_only_inside():
    zone = Zone("ZONE_A", "Restricted", POLYGON, "RESTRICTED", "HIGH")
    engine = ZoneEngine()
    candidates, relations = engine.evaluate_person(
        video_id="VID_1", timestamp_sec=1.0, frame_index=30,
        bbox_xyxy=(400, 200, 600, 600), frame_width=1000, frame_height=1000,
        track_id=17, zones=[zone], detection_confidence=0.95,
    )
    assert relations["ZONE_A"] == "INSIDE"
    assert len(candidates) == 1
    assert candidates[0].event_type == "RESTRICTED_ZONE_INTRUSION"
    assert candidates[0].track_id == 17


def test_zone_engine_does_not_create_event_for_boundary():
    zone = Zone("ZONE_A", "Restricted", POLYGON)
    engine = ZoneEngine()
    # footpoint x=0.2 exactly on polygon's left edge
    candidates, relations = engine.evaluate_person(
        video_id="VID_1", timestamp_sec=1.0, frame_index=30,
        bbox_xyxy=(100, 100, 300, 500), frame_width=1000, frame_height=1000,
        track_id=17, zones=[zone],
    )
    assert relations["ZONE_A"] == "BOUNDARY"
    assert candidates == []
