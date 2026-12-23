# Safety Intelligence Module — Design Notes

## Processing sequence

1. Receive frame observations and tracked person detections from Member 1.
2. Evaluate each tracked worker against configured restricted polygons and machinery-danger polygons.
3. Accept future PPE/behavior candidate events from their agreed modules without duplicating perception work.
4. Pass frame-level candidates through one generic temporal confirmation engine.
5. Assign configurable provisional severity and build a normalized incident payload.
6. Calculate an explainable score from confirmed incidents only, when coverage is verified.
7. Aggregate confirmed incidents into explainable recurring-risk summaries.
8. Return structured results to Member 3; do not write to the database from this module.

## Current engine responsibilities

- `ZoneEngine`: checks bottom-centre worker point against `RESTRICTED` polygons.
- `ProximityEngine`: checks the same point against `MACHINERY_DANGER` polygons. It does not detect equipment or estimate physical metres.
- `TemporalEventEngine`: event-specific observation/duration/confidence thresholds, maximum detection gap, confirmation, cooldown, duplicate suppression and monotonic timestamp checks.
- `SeverityEngine` + `IncidentBuilder`: provisional severity with contextual escalation and backend-neutral incident output.
- `SafetyScoreEngine`: scoped, time-windowed, duplicate-ID-aware score from confirmed incidents; withholds score without verified coverage.
- `RecurringRiskEngine`: transparent zone/event aggregation; not accident prediction.

## Core design principles

- Detection is an observation; incident is a temporally confirmed event.
- UNKNOWN/insufficient visibility must not become a confirmed PPE violation.
- One continuous condition must not produce one incident per frame.
- Time is measured using source-video timestamps, not assumed FPS.
- Severity and scoring parameters are configuration, not hard-coded claims about safety standards.
- Risk is recurring-risk analysis unless valid labelled outcomes justify a separately validated predictive model.
- The module is backend-neutral and has no direct FastAPI, PostgreSQL or React dependency.

## Current implementation scope

The independent implementation includes geometry validation, restricted-zone candidate generation, configured machinery-danger polygon evaluation wired into the main pipeline, temporal confirmation, severity mapping, incident-payload construction, score calculation, recurring-risk aggregation and synthetic tests. PPE association remains blocked on the actual AI output and agreed visibility semantics. Pose/action recognition remains blocked on mentor-approved scope and suitable data.

## Known limitations

- Bottom-centre point-in-polygon analysis is an image-space heuristic; perspective and camera placement affect interpretation.
- Machinery polygons must be configured or supplied by an equipment/perception layer. The module does not identify machinery.
- Score weights and severity defaults are provisional and require domain review.
- Synthetic unit/integration tests do not establish model accuracy or operational safety performance.
- Evidence frame extraction and media storage are backend responsibilities.
