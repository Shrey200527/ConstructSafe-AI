import pytest
from safety_intelligence.detection_adapter import load_detection_export, normalize_class_name

def valid_payload():
    return {"video_id":"v1","source_video":"clip.mp4","bbox_format":"xyxy_pixels",
            "frames":[{"frame_index":0,"timestamp_sec":0.0,"detections":[
                {"class":"Hardhat","bbox_xyxy":[1,2,10,12],"confidence":0.9}]}]}

def test_class_aliases_normalize():
    assert normalize_class_name("NO-Hardhat") == "no_helmet"
    assert normalize_class_name("Safety Vest") == "vest"
    assert normalize_class_name("Person") == "person"

def test_valid_export_preserves_missing_track_id_as_none():
    frame=load_detection_export(valid_payload())["frames"][0]
    assert frame["detections"][0]["track_id"] is None
    assert frame["detections"][0]["class_normalized"] == "helmet"

def test_rejects_unsupported_bbox_format():
    p=valid_payload(); p["bbox_format"]="xywh"
    with pytest.raises(ValueError): load_detection_export(p)

def test_rejects_out_of_order_timestamps():
    p=valid_payload()
    p["frames"].append({"frame_index":1,"timestamp_sec":-1,"detections":[]})
    with pytest.raises(ValueError): load_detection_export(p)

def test_rejects_invalid_bbox():
    p=valid_payload(); p["frames"][0]["detections"][0]["bbox_xyxy"]=[1,2,1,4]
    with pytest.raises(ValueError): load_detection_export(p)
