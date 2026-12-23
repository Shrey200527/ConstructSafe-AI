# ConstructSafe AI — Member 2 Safety Intelligence

This is the independent, backend-neutral Safety Intelligence workstream. It consumes tracked observations and configured site zones; it does not own computer vision inference, persistence, or UI implementation.

## Ownership boundaries

- **Member 1:** object detection, PPE detections, video inference, and persistent worker tracking.
- **Member 2:** contextual rules, restricted-zone and configured machinery-danger evaluation, temporal confirmation, severity, incident payloads, safety scoring, and recurring-risk summaries.
- **Member 3:** FastAPI, database persistence, processing jobs, evidence storage, and report generation.
- **Member 4:** React dashboard, upload flow, incident centre, zone-configuration UI, and analytics views.

## Current independent implementation

- `geometry.py`: validates frame boxes and computes a normalized bottom-centre worker reference point; point-in-polygon relation.
- `zone_engine.py`: creates restricted-zone intrusion candidates.
- `proximity_engine.py`: creates worker-in-configured-machinery-danger-polygon candidates. It does not detect equipment or calculate real-world distance.
- `temporal_engine.py`: temporal confirmation, gap tolerance, duplicate suppression, cooldown, timestamp-order validation.
- `severity_engine.py`: configurable provisional event severity with contextual escalation.
- `incident_builder.py`: backend-neutral confirmed-incident payload.
- `safety_score.py`: configurable 0–100 decision-support indicator, coverage gate, scope and time-window filtering.
- `risk_assessment.py`: transparent recurring-risk aggregation; not accident prediction.
- `pipeline.py`: wires both restricted-zone and machinery-danger-zone engines into the same per-frame worker pass; accepts additional candidates from later modules.

## Zone configuration contract

Pass both zone types in the `zones` argument:

- `RESTRICTED`: generates `RESTRICTED_ZONE_INTRUSION` candidates.
- `MACHINERY_DANGER`: generates `UNSAFE_PROXIMITY` candidates.

Both are normalized polygons relative to the source frame. The worker reference point is the bottom-centre of their person bounding box. A machinery-danger polygon must be configured by the project team or supplied by a future equipment/perception layer. This is an image-space overlap rule, not a physical-distance calculation.

## Run locally (Git Bash, from repository root)

```bash
source .venv/Scripts/activate
python -m pip install pytest
export PYTHONPATH="$PWD/ai/src"
python -m pytest ai/tests/safety_intelligence -v
python ai/examples/member2_smoke_test.py
```

The current package test suite contains **55 passing synthetic software tests** in the supplied development environment. Your local environment should reproduce the result. These tests do not validate the accuracy of YOLO, tracking, real-world distances, or construction-site safety outcomes.

## Processing rules

1. Use one `SafetyIntelligencePipeline` instance per recorded video.
2. Pass frames in non-decreasing source-video timestamp order.
3. Supply stable non-null `track_id` values for workers. Untracked people are skipped for track-dependent zone/proximity events.
4. Pass `zones` containing both restricted and machinery-danger polygons.
5. Only set `coverage_verified=True` when adequate processing/assessment coverage has been checked.
6. Call `finalize()` with a timestamp not earlier than the last processed frame.
7. Call `reset()` or create a new pipeline for the next video.

## Explicitly not implemented pending other workstreams

- PPE-to-worker association and NO_HELMET/NO_VEST decisions: wait for Member 1's actual model classes, boxes, tracking semantics and occlusion/visibility contract.
- Model inference/tracking: Member 1 owns this.
- Database persistence, evidence-file extraction/storage and PDF generation: Member 3 owns this.
- React UI and dashboard: Member 4 owns this.
- Pose/action recognition: only after mentor approval and suitable data.

## Calibration and safety limitations

Severity defaults and score penalties are provisional engineering parameters, not legal requirements or certified safety standards. The mentor and relevant safety-domain expertise must review them before operational claims. Recurring-risk output is a rule-based summary of observed confirmed incidents, not an accident probability. Evidence media extraction/storage remains a backend responsibility; this module returns evidence frame indices only.
