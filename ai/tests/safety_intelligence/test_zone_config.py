import json

import pytest

from safety_intelligence.zone_config import load_zones, zones_from_dict


def valid_config():
    return {
        "schema_version": "1.0",
        "site_id": "SITE_001",
        "zones": [
            {
                "zone_id": "ZONE_A",
                "name": "Restricted area",
                "zone_type": "RESTRICTED",
                "criticality": "HIGH",
                "polygon": [
                    [0.1, 0.1],
                    [0.8, 0.1],
                    [0.8, 0.8],
                    [0.1, 0.8],
                ],
            },
            {
                "zone_id": "MACHINE_CRANE_01",
                "name": "Crane danger area",
                "zone_type": "MACHINERY_DANGER",
                "criticality": "CRITICAL",
                "polygon": [
                    [0.2, 0.2],
                    [0.7, 0.2],
                    [0.7, 0.7],
                    [0.2, 0.7],
                ],
            },
        ],
    }


def test_loads_restricted_and_machinery_zones():
    zones = zones_from_dict(valid_config())

    assert len(zones) == 2
    assert zones[0].zone_type == "RESTRICTED"
    assert zones[1].zone_type == "MACHINERY_DANGER"
    assert zones[1].criticality == "CRITICAL"


def test_rejects_duplicate_zone_ids():
    config = valid_config()
    config["zones"][1]["zone_id"] = "ZONE_A"

    with pytest.raises(ValueError, match="Duplicate zone_id"):
        zones_from_dict(config)


def test_rejects_unsupported_zone_type():
    config = valid_config()
    config["zones"][0]["zone_type"] = "UNSUPPORTED"

    with pytest.raises(ValueError, match="zone_type"):
        zones_from_dict(config)


def test_rejects_out_of_range_polygon_coordinates():
    config = valid_config()
    config["zones"][0]["polygon"][0] = [1.5, 0.1]

    with pytest.raises(ValueError, match="[Nn]ormalized polygon coordinates"):
        zones_from_dict(config)


def test_rejects_boolean_polygon_coordinates():
    config = valid_config()
    config["zones"][0]["polygon"][0] = [True, 0.1]

    with pytest.raises(ValueError, match="coordinates must be numbers"):
        zones_from_dict(config)


def test_rejects_missing_site_id():
    config = valid_config()
    del config["site_id"]

    with pytest.raises(ValueError, match="site_id"):
        zones_from_dict(config)


def test_loads_zones_from_json_file(tmp_path):
    config_path = tmp_path / "site_zones.json"
    config_path.write_text(json.dumps(valid_config()), encoding="utf-8")

    zones = load_zones(config_path)

    assert len(zones) == 2
    assert zones[0].zone_id == "ZONE_A"
    assert zones[1].zone_id == "MACHINE_CRANE_01"


def test_rejects_malformed_json(tmp_path):
    config_path = tmp_path / "invalid.json"
    config_path.write_text("{invalid json", encoding="utf-8")

    with pytest.raises(ValueError, match="Invalid JSON"):
        load_zones(config_path)

def test_loaded_zones_generate_confirmed_pipeline_incidents():
    from safety_intelligence.pipeline import SafetyIntelligencePipeline
    from safety_intelligence.temporal_engine import EventThreshold, TemporalConfig

    config = valid_config()
    zones = zones_from_dict(config)

    pipeline = SafetyIntelligencePipeline(
        temporal_config=TemporalConfig(
            default_threshold=EventThreshold(
                min_duration_sec=1.0,
                min_observations=3,
                min_confidence=0.5,
            ),
            max_gap_sec=0.75,
            cooldown_sec=2.0,
        )
    )

    incidents = []

    for frame_index, timestamp in enumerate((0.0, 0.5, 1.0)):
        incidents.extend(
            pipeline.process_frame(
                video_id="VID_ZONE_CONFIG_TEST",
                timestamp_sec=timestamp,
                frame_index=frame_index,
                frame_width=1000,
                frame_height=1000,
                person_detections=[
                    {
                        "track_id": 17,
                        "bbox_xyxy": [400, 200, 600, 600],
                        "confidence": 0.95,
                    }
                ],
                zones=zones,
            )
        )

    assert len(incidents) == 2
    assert {
        incident["event_type"] for incident in incidents
    } == {
        "RESTRICTED_ZONE_INTRUSION",
        "UNSAFE_PROXIMITY",
    }
    assert all(incident["track_id"] == 17 for incident in incidents)
    assert all(incident["video_id"] == "VID_ZONE_CONFIG_TEST" for incident in incidents)