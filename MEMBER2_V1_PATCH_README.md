# Member 2 V1 detection integration patch

This patch updates the Member 2 integration layer to consume Member 1's canonical V1 detection exports while retaining compatibility with the legacy export format.

## Files included

- `ai/src/safety_intelligence/detection_adapter.py` — validates V1 and legacy exports; normalizes `class_name`/`class`, retains track IDs, validates frame dimensions and pixel bounding boxes.
- `ai/src/safety_intelligence/real_detection_workflow.py` — derives dimensions from V1 `video_metadata`; legacy callers can continue to supply dimensions explicitly.
- `ai/src/safety_intelligence/ppe_association.py` — fixes evidence extraction so V1 `class_name` is accepted (legacy `class` remains supported).
- Two new V1 adapter/workflow test files under `ai/tests/safety_intelligence/`.

## Apply

From the repository root, first create a backup branch and confirm the working tree. Do not add `member2_workflow_report.json` to this branch.

```bash
git status
git branch backup/member2-v1-before-adapter-patch
```

Extract this ZIP into the repository root, allowing the three source files to be replaced and the two test files to be added.

## Validate

From the repository root, with the AI virtual environment activated:

```bash
export PYTHONPATH="$PWD/ai/src"
python -m pytest ai/tests/safety_intelligence -q
```

The patch was validated against the Member 1 V1 sample exports `sample_detections_v1_constructelligence.json` and `sample_detections_testing_video2.json`, along with the existing Safety Intelligence test suite. The test run in the patch-validation environment completed with 97 passed.

## Important safety semantics retained

- Missing PPE detections remain `UNKNOWN`, never `ABSENT`.
- Explicitly validated absence is still required before a PPE violation candidate can be created.
- Person track IDs are preserved; PPE detections remain untracked.
- Safety Score remains unverified (`INSUFFICIENT_COVERAGE`) unless coverage is explicitly established elsewhere.
- Zone and proximity analysis still requires configured zones.
- BehaviorEngine accepts explicit upstream pose observations.
- Supported events: FALL_LIKE_EVENT, UNSAFE_POSTURE.
- Required fields: track_id, event_type, confidence, pose_model, evidence.
- process_detection_export() accepts behavior_observations_by_frame, keyed by source frame_index.
- zone_config_path loads and validates JSON zone configuration.
- Behaviour status is NOT_AVAILABLE when pose observations are not supplied.
- Actual pose-model integration and validation remain pending.

## Scope

This patch fixes V1 data ingestion and workflow compatibility. It does not claim that PPE absence validation, zone calibration, machinery detection, behavior analysis, or verified Safety Score coverage are complete.
