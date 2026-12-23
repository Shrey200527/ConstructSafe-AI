from safety_intelligence.detection_adapter import load_detection_export
from safety_intelligence.ppe_association import associate_frame_ppe

def det(cls, box, conf=0.9):
    return {"class":cls,"class_normalized":cls,"bbox_xyxy":box,"confidence":conf,"track_id":None}

def test_helmet_inside_head_region_is_present_and_missing_vest_unknown():
    items=[det("person",[0,0,100,200]),det("helmet",[35,5,65,35])]
    result=associate_frame_ppe(items)[0]
    assert result["ppe_status"] == {"helmet":"PRESENT","vest":"UNKNOWN"}

def test_no_ppe_detection_is_unknown_not_absent():
    result=associate_frame_ppe([det("person",[0,0,100,200])])[0]
    assert result["ppe_status"] == {"helmet":"UNKNOWN","vest":"UNKNOWN"}

def test_ppe_outside_region_is_not_assigned():
    items=[det("person",[0,0,100,200]),det("helmet",[35,120,65,150])]
    assert associate_frame_ppe(items)[0]["ppe_status"]["helmet"] == "UNKNOWN"

def test_overlapping_person_regions_mark_ambiguous():
    items=[det("person",[0,0,100,200]),det("person",[0,0,100,200]),det("helmet",[35,5,65,35])]
    results=associate_frame_ppe(items)
    assert all(x["association_ambiguous"]["helmet"] for x in results)
    assert all(x["ppe_status"]["helmet"] == "UNKNOWN" for x in results)
