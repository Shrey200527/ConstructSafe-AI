# ConstructSafe AI
## Member 2 — Safety Intelligence Handoff Document

**Project:** AI-Driven Construction Site Safety Intelligence and Compliance Monitoring Platform  
**Module Owner:** Member 2 — Safety Intelligence  
**Status:** Core implementation completed; real-model integration pending.

---

## 1. Module Overview

The Safety Intelligence module transforms raw computer-vision detections into meaningful construction-site safety observations, candidate violations, temporally confirmed incidents, severity classifications, safety scores, and recurring-risk assessments.

It acts as the intelligence layer between the computer-vision perception pipeline and the backend persistence and dashboard layers.

### Position in the system architecture

Recorded Video → Frame Extraction → Object Detection → Object Tracking → Safety Intelligence → Incident Management → Backend → Dashboard

The module is designed to process structured detection data rather than directly controlling video capture or model inference.

---

## 2. Implemented Components

| Component | Responsibility |
|---|---|
| Detection Adapter | Validates and normalizes model detection exports. |
| PPE Association | Associates detected helmets and vests with person bounding boxes. |
| PPE Violation Engine | Generates candidates from explicitly validated PPE absence observations. |
| Zone Engine | Identifies workers entering configured restricted zones. |
| Proximity Engine | Identifies workers inside configured machinery danger regions. |
| Temporal Engine | Confirms events using observation count, duration, confidence, and continuity. |
| Severity Engine | Assigns provisional severity classifications to confirmed event types. |
| Incident Builder | Converts temporally confirmed events into structured incidents. |
| Safety Score | Calculates a configurable safety score from confirmed incidents. |
| Risk Assessment | Identifies recurring risk patterns using incident history. |
| Pipeline | Coordinates the safety intelligence components. |
| Real Detection Workflow | Connects normalized detection exports to the Safety Intelligence pipeline. |

---

## 3. Input Requirements

The current detection adapter expects a structured JSON export containing:

- `video_id`
- `source_video`
- `bbox_format`
- `frames`

Each frame contains:

- `frame_index`
- `timestamp_sec`
- `detections`

Each detection contains normalized class information, pixel bounding-box coordinates, and confidence.

### Detection format

The supported bounding-box format is:

`xyxy_pixels`

Coordinates represent:

`[x1, y1, x2, y2]`

### Tracking dependency

Persistent `track_id` values are required for reliable worker-level temporal analysis.

The same worker must retain the same track ID across consecutive sampled frames wherever tracking is reliable.

The detection adapter does not invent missing track IDs.

**Upstream dependency:** Member 1 is responsible for object detection, tracking, and producing persistent person identities.

---

## 4. PPE Intelligence

The PPE association component currently supports helmet and vest association.

It uses spatial relationships between the person's bounding box and PPE detection bounding boxes.

- Helmet association considers the upper region of the person's bounding box.
- Vest association considers the torso region.
- Ambiguous associations are not assigned to an individual.
- Positive detections can produce PRESENT observations.
- Missing detections produce UNKNOWN observations.

### Important validation principle

A missing helmet or vest detection does not automatically establish a PPE violation.

The PPE violation engine generates candidates only when an observation explicitly identifies:

- PPE state as `ABSENT`.
- Validated absence evidence.
- A valid worker track ID.
- A valid confidence value.

This prevents false violations caused by missed detections or incomplete frames.

---

## 5. Temporal Confirmation and Incident Generation

Candidate events are passed to the temporal engine.

The current default configuration includes:

| Parameter | Default |
|---|---:|
| Minimum duration | 1.0 second |
| Minimum observations | 3 |
| Minimum confidence | 0.5 |
| Maximum observation gap | 1.0 second |
| Cooldown | 5.0 seconds |

These are configurable implementation defaults, not externally validated construction-safety standards.

The temporal engine evaluates continuity before promoting candidates to confirmed events.

The incident builder then generates structured incidents with identifiers, event details, severity, explanations, and contributing factors.

---

## 6. Event Types and Severity

The current provisional severity mapping includes:

| Event Type | Default Severity |
|---|---|
| NO_HELMET | MEDIUM |
| NO_VEST | MEDIUM |
| Restricted-zone intrusion | HIGH |
| Machinery proximity | HIGH |
| Fall-like event | CRITICAL |

These classifications are configurable starting assumptions and must be calibrated against project requirements and domain expertise.

---

## 7. Safety Score and Risk Assessment

### Safety Score

The Safety Score component calculates a configurable score using confirmed incidents and configured penalty parameters.

The score is not presented as verified when video coverage has not been established.

When coverage is unverified, the assessment returns an unavailable score with the status:

`INSUFFICIENT_COVERAGE`

### Recurring-risk assessment

The risk assessment component evaluates recurring patterns using factors such as event frequency, zones, and contributing workers.

It is a rule-based assessment, not a prediction of accident probability.

When there is insufficient verified coverage or incident evidence, the result is:

`INSUFFICIENT_DATA`

---

## 8. Module Integration Responsibilities

### Member 1 — Computer Vision and Tracking

Responsible for providing:

- Frame-level person detections.
- Helmet and vest detections.
- Bounding boxes in the agreed coordinate format.
- Confidence scores.
- Frame indices and timestamps.
- Persistent worker track IDs.
- Documented inference and tracking configuration.

### Member 2 — Safety Intelligence

Responsible for:

- PPE association.
- PPE violation candidate generation.
- Zone and proximity analysis.
- Temporal event confirmation.
- Severity classification.
- Incident generation.
- Safety Score calculation.
- Recurring-risk assessment.

### Member 3 — Backend and Database

Responsible for:

- Video upload and processing jobs.
- Incident persistence.
- Database schema and migrations.
- Evidence storage and retrieval.
- API integration.
- Report generation.

### Member 4 — Frontend and Dashboard

Responsible for:

- Video processing status.
- Safety Score visualization.
- Incident listings.
- Severity indicators.
- Evidence presentation.
- Zone-wise and recurring-risk analytics.

---

## 9. Current Limitations and Pending Validation

The following items remain dependent on upstream integration or further calibration:

1. Persistent tracking IDs must be supplied by Member 1.
2. Real sustained PPE violations require reliable, validated absence evidence.
3. PPE association must be evaluated against actual model-generated detections.
4. Restricted-zone and machinery-proximity analysis require configured site polygons.
5. Physical proximity distances require appropriate site calibration.
6. Severity classifications and Safety Score weights require domain calibration.
7. Full-video coverage must be verified before reporting a valid Safety Score.
8. Real-world validation must establish detection quality and false-positive/false-negative behavior.

The current implementation does not claim safety-critical certification or production readiness.

---

## 10. Execution and Testing

### Run the real detection workflow

From the repository root:

```bash
python ai/examples/run_member2_workflow.py \
  --json "ai/samples/sample_detections.json" \
  --width 480 \
  --height 854 \
  --out "member2_workflow_report.json"
```

### Run Safety Intelligence tests

```bash
pytest ai/tests/safety_intelligence/ -q
```

The workflow report includes detection metadata, PPE association summaries, incident results, Safety Score status, risk assessment, and known limitations.

---

## 11. Next Integration Milestones

| Milestone | Dependency | Status |
|---|---|---|
| Core Safety Intelligence implementation | Member 2 | Completed |
| Integration into `develop` | Repository | Completed |
| Detection and tracking integration | Member 1 | Pending |
| Backend incident contract | Member 3 | Pending |
| Dashboard integration | Member 4 | Pending |
| End-to-end real-video validation | All members | Pending |
| Site-specific calibration | Project team | Pending |

---

## 12. Conclusion

The Member 2 Safety Intelligence layer has completed its core implementation and has been integrated into the project's development branch.

The next phase focuses on integration with actual model-generated detections, backend incident persistence, and end-to-end validation.

The module provides the foundation for converting computer-vision observations into structured and explainable construction-site safety intelligence.