# Member 2 — Independent Work Checklist and Integration Gates

## Completed in this work package

- [x] Additional temporal, zone, score, risk and lifecycle edge-case tests.
- [x] Pipeline integration of `ProximityEngine` against `MACHINERY_DANGER` zones.
- [x] Numeric and configuration validation for geometry, temporal thresholds, score configuration and risk configuration.
- [x] Global non-decreasing frame timestamp validation.
- [x] Candidate video identity validation at the pipeline boundary.
- [x] Pipeline tests for machine proximity, restricted-zone + proximity coexistence and multiple workers.
- [x] Updated architecture notes and proposed event contract.

## Local verification commands

```bash
source .venv/Scripts/activate
export PYTHONPATH="$PWD/ai/src"
python -m pytest ai/tests/safety_intelligence -v
python ai/examples/member2_smoke_test.py
```

The supplied development copy passes 55 synthetic tests. Re-run locally after applying this work package.

## Can proceed independently

- [ ] Review the zone polygons and their coordinate convention with the team.
- [ ] Review temporal thresholds and gap/cooldown behaviour using the expected frame-sampling rate.
- [ ] Confirm severity defaults with the mentor/safety-domain reviewer.
- [ ] Confirm score weights, component caps and recurrence handling with the mentor.
- [ ] Add a reproducible example for `UNSAFE_PROXIMITY` to the project demo documentation.
- [ ] Review API contract with Member 3 and agree the exact `ConfirmedIncident` response fields.

## Wait for Member 1

- [ ] PPE-to-worker association.
- [ ] NO_HELMET / NO_VEST state decisions and PRESENT / ABSENT / UNKNOWN semantics.
- [ ] Actual tracked detection JSON integration.
- [ ] Real-video calibration of worker boxes, zone point and temporal thresholds.
- [ ] Pose/action-based behavior engine.

## Wait for Member 3

- [ ] Database persistence integration.
- [ ] Evidence frame/clip storage adapter.
- [ ] API response mapping and PDF report integration.

## Wait for Member 4

- [ ] Frontend zone editor integration and API-driven incident display.

## Release/integration gate

Do not call the module production-ready until the team has agreed the schemas, reviewed score/severity parameters, exercised it on representative recorded videos, checked false positives/false negatives, and completed the backend-to-frontend end-to-end workflow.
