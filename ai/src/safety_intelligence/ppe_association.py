"""Conservative frame-level PPE-to-person association.

Only positive PPE detections can produce PRESENT. A missing PPE detection is
UNKNOWN, not ABSENT, because detector recall/visibility are not established.
Association is frame-local; persistent worker IDs must come from tracking.
"""
from __future__ import annotations
from typing import Any

def _center(box):
    return ((box[0]+box[2])/2, (box[1]+box[3])/2)

def _inside(point, region):
    x,y=point
    return region[0] <= x <= region[2] and region[1] <= y <= region[3]

def _person_region(box, kind):
    x1,y1,x2,y2=box
    w=x2-x1; h=y2-y1
    if kind=="helmet":
        return (x1+0.12*w, y1, x2-0.12*w, y1+0.38*h)
    return (x1+0.10*w, y1+0.25*h, x2-0.10*w, y1+0.78*h)

def associate_frame_ppe(detections: list[dict[str, Any]]) -> list[dict[str, Any]]:
    people=[d for d in detections if d["class_normalized"]=="person"]
    ppe=[d for d in detections if d["class_normalized"] in {"helmet","vest"}]
    results=[]
    for person_idx, person in enumerate(people):
        states={"helmet":"UNKNOWN","vest":"UNKNOWN"}
        evidence={"helmet":None,"vest":None}
        ambiguity={"helmet":False,"vest":False}
        for kind in ("helmet","vest"):
            region=_person_region(person["bbox_xyxy"],kind)
            candidates=[]
            for item in ppe:
                if item["class_normalized"] != kind:
                    continue
                if _inside(_center(item["bbox_xyxy"]),region):
                    candidates.append(item)
            # If the PPE centre is also inside another worker's corresponding
            # region, do not arbitrarily assign it to either worker.
            unambiguous=[]
            for item in candidates:
                owners=[]
                c=_center(item["bbox_xyxy"])
                for other in people:
                    if _inside(c,_person_region(other["bbox_xyxy"],kind)):
                        owners.append(other)
                if len(owners)==1:
                    unambiguous.append(item)
                else:
                    ambiguity[kind]=True
            if unambiguous:
                best=max(unambiguous,key=lambda x:x["confidence"])
                states[kind]="PRESENT"
                evidence[kind]={
                    "class": best.get("class_name", best.get("class", best["class_normalized"])),
                    "class_normalized": best["class_normalized"],
                    "confidence": best["confidence"],
                    "bbox_xyxy": best["bbox_xyxy"],
                }
        results.append({
            "person_detection_index":person_idx,
            "track_id":person.get("track_id"),
            "person_bbox_xyxy":person["bbox_xyxy"],
            "person_confidence":person["confidence"],
            "ppe_status":states,
            "ppe_evidence":evidence,
            "association_ambiguous":ambiguity,
            "identity_scope":"FRAME_LOCAL" if person.get("track_id") is None else "TRACKED",
        })
    return results
