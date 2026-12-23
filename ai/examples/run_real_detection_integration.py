"""Run Member 2 PPE association against Member 1's actual detection JSON."""
from __future__ import annotations
import argparse, json
from collections import Counter
from pathlib import Path
import cv2
from safety_intelligence.detection_adapter import load_detection_export
from safety_intelligence.ppe_association import associate_frame_ppe

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--json",required=True)
    ap.add_argument("--video",required=True)
    ap.add_argument("--out",default="member2_real_data_report.json")
    args=ap.parse_args()
    payload=load_detection_export(json.loads(Path(args.json).read_text(encoding="utf-8")))
    cap=cv2.VideoCapture(args.video)
    if not cap.isOpened():
        raise RuntimeError(f"Could not open video: {args.video}")
    fps=cap.get(cv2.CAP_PROP_FPS); count=int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    width=int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)); height=int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    cap.release()
    if width<=0 or height<=0 or fps<=0:
        raise RuntimeError("Video metadata is invalid")
    frame_reports=[]
    totals=Counter()
    for frame in payload["frames"]:
        if frame["frame_index"] >= count:
            raise ValueError(f"Frame {frame['frame_index']} exceeds video frame count {count}")
        associated=associate_frame_ppe(frame["detections"])
        for person in associated:
            for ppe,status in person["ppe_status"].items():
                totals[f"{ppe}_{status}"] += 1
        frame_reports.append({
            "frame_index":frame["frame_index"],
            "timestamp_sec":frame["timestamp_sec"],
            "person_count":len(associated),
            "workers":associated,
        })
    report={
        "video_id":payload["video_id"],
        "source_video":payload["source_video"],
        "video_metadata":{"fps":fps,"frame_count":count,"duration_sec":count/fps,"width":width,"height":height},
        "detection_export":{"sampled_frame_count":len(frame_reports),"track_ids_available":any(
            d.get("track_id") is not None for f in payload["frames"] for d in f["detections"]
        )},
        "association_summary":dict(totals),
        "frames":frame_reports,
        "limitations":[
            "Frame-local PPE association only; the supplied export has no persistent track_id values.",
            "Only six sampled frames are represented in the supplied detection JSON; this is not continuous video inference.",
            "Missing helmet/vest detections are UNKNOWN, not ABSENT. No reliable negative-PPE class evidence was present in this export.",
            "No zone polygons or machinery danger polygons were supplied, so zone/proximity incidents cannot be truthfully evaluated on this clip.",
            "Temporal confirmation, incident counts, safety score and recurring-risk are withheld because sparse untracked samples cannot establish continuous event duration or verified coverage."
        ]
    }
    Path(args.out).write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps({"output":args.out,"video_metadata":report["video_metadata"],
                      "detection_export":report["detection_export"],
                      "association_summary":report["association_summary"]},indent=2))
if __name__=="__main__": main()
