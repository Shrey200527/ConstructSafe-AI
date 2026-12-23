# Member 2 — Real Detection Integration Findings

## Inputs inspected
- Video: `testing_video_1.mp4`
- Detection export: `sample_detections.json`
- Video ID: `VID_001`
- Video metadata: 480x854, 30 FPS, 383 frames, 12.7667 seconds
- Export: six sampled frames (indices/timestamps are in the JSON), `xyxy_pixels`
- Persistent `track_id`: absent from every detection.

## Actual frame-level PPE association run
The integration script validates the export and associates positive helmet/vest detections to person head/torso regions conservatively.

Observed person/PPE states across the six exported frames:
- Helmet PRESENT: 10
- Helmet UNKNOWN: 9
- Vest PRESENT: 4
- Vest UNKNOWN: 15
- ABSENT states: 0 (intentionally; absence cannot be inferred from this export).

These are association outcomes, not model precision/recall or compliance accuracy. They have not been compared with manual ground truth.

## What this proves
- The supplied detection JSON can be parsed and validated.
- Pixel-coordinate boxes and class aliases can be normalized.
- Positive PPE detections can be associated with person regions at frame level.
- Ambiguous multi-person matches are withheld rather than arbitrarily assigned.
- Missing detections remain UNKNOWN.

## What it does not prove
- Persistent worker-level compliance across frames: no tracking IDs.
- Continuous temporal violations: only six sampled frames across a 12.77-second clip.
- PPE absence: no negative PPE classes in this export.
- Zone intrusion or machinery proximity: no calibrated/configured polygons were supplied.
- Validated safety score or recurring risk: coverage and continuous event evidence are insufficient.

## Required upstream handoff from Member 1
For each sampled/inferred frame, provide:
`frame_index`, `timestamp_sec`, `person`/PPE `class`, `bbox_xyxy`, `confidence`, persistent `track_id` for each person, plus video width/height and source video ID. Use a stable tracking method (e.g. ByteTrack/BoT-SORT) and document tracker configuration. Track IDs must persist within one video, not across unrelated videos.

For PPE absence, either provide explicit negative-class detections with validated semantics or provide an independently evaluated visibility/occlusion policy. Do not equate a missing positive detection with missing PPE.

## Run locally
From repository root:
```bash
source .venv/Scripts/activate
export PYTHONPATH="$PWD/ai/src"
python -m pytest ai/tests/safety_intelligence -v
python ai/examples/run_real_detection_integration.py --json /path/to/sample_detections.json --video /path/to/testing_video_1.mp4 --out member2_real_data_report.json
```
