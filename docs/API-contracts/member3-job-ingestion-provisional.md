# ConstructSafe AI — Job Result Ingestion API (PROVISIONAL — Member 3)

**Status:** Provisional backend contract — implemented on `feature/backend-api`, pending team review.
**AUTH REQUIRED BEFORE PRODUCTION/MERGE:** `POST /api/v1/jobs/{job_id}/results` and `POST /api/v1/jobs/{job_id}/status` are intended for the internal analysis worker only. No authentication mechanism has been approved yet; no credentials are configured and CORS/middleware are unchanged.

## Endpoints

### `POST /api/v1/jobs/{job_id}/results`

Submits `SafetyIntelligencePipeline.finalize()` output for a processing job and marks the job `COMPLETED` in a single transaction.

Request envelope:

```json
{
  "coverage_verified": false,
  "frames_processed": 120,
  "window_start_sec": null,
  "window_end_sec": null,
  "final_timestamp_sec": 40.0,
  "model_name": "yolo-test",
  "model_version": "v1",
  "pipeline_version": "si-0.1",
  "result": {
    "video_id": "<Member 2 free-form string — informational only>",
    "incidents": [ /* ConfirmedIncident.to_dict() entries */ ],
    "safety_score": { /* SafetyScoreResult.to_dict() */ },
    "risk_assessments": [ /* RiskAssessment.to_dict() entries */ ]
  }
}
```

Rules:

- Canonical `video_id` is resolved from `processing_jobs.video_id`; the payload `video_id` strings are never used as foreign keys.
- Member 2's `incident_id` (`INC-...`) is stored as `source_incident_id`; the backend assigns the canonical UUID primary key.
- `confirmation_status` is always `"CONFIRMED"` for ingested rows; lifecycle `status` comes from the payload (`"OPEN"` initially — the lifecycle value set remains **provisional pending Member 4 approval**).
- `event_key` is treated as opaque; dedup uses the existing `UNIQUE (video_id, event_key)` — duplicates are skipped and counted, never fatal.
- Zone strings resolve to `zones.id` when a matching row exists; `"ALL"`/`"UNASSIGNED"` and unknown values keep `zone_pk = NULL` and are preserved verbatim in `zone_ref`/`zone_id`. No zone rows are created.
- `window_*` and provenance fields (`model_name`, `model_version`, `pipeline_version`) are stored on score/risk rows and the job when supplied; nothing is invented.
- Coverage consistency is validated up front (mirroring DB check constraints): `CALCULATED` scores and non-`INSUFFICIENT_DATA` risk levels require `coverage_verified=true` → `422 VALIDATION_ERROR`. Validation runs **before** the replay path, so invalid payloads are rejected even for completed jobs.

Response `200 OK`:

```json
{
  "job_id": "<uuid>",
  "video_id": "<uuid>",
  "status": "COMPLETED",
  "incidents_created": 2,
  "incidents_skipped_duplicates": 0,
  "safety_score_id": "<uuid>",
  "risk_assessment_ids": ["<uuid>"],
  "replayed": false,
  "completed_at": "2026-12-24T09:10:40.907095Z"
}
```

Errors: `404 JOB_NOT_FOUND`, `409 JOB_INVALID_STATE` (job `FAILED`/`CANCELLED`), `409 DUPLICATE_RESULT` (unique-constraint conflict, e.g. concurrent writer on the same `event_key`), `422 VALIDATION_ERROR`, `500 INTERNAL_ERROR` (full rollback on persistence failure; DB details are never exposed).

#### Concurrency & locking (provisional)

- The job row is fetched with `SELECT ... FOR UPDATE` (`with_for_update()`) before the state check in both POST endpoints, serializing concurrent submissions/status updates for the same job on **PostgreSQL**.
- **Limitation:** the SQLite test database silently ignores `FOR UPDATE`, so row-lock behavior is unverified by the test suite. A Postgres-backed concurrency test is still required before merge.
- Cross-job races on the same video (two different jobs emitting the same `event_key`) are handled by pre-fetch dedup plus an `IntegrityError → 409 DUPLICATE_RESULT` mapping; no partial writes are possible because persistence is a single transaction.
- Residual gap: `safety_scores`/`risk_assessments` have no uniqueness constraint per job, so a theoretical race that bypasses the job lock (e.g. direct DB writes) could still duplicate snapshots. Acceptable for the provisional single-worker design.

#### Replay / idempotency semantics (provisional)

- Resubmitting to a `COMPLETED` job performs **no writes** and returns `200` with `replayed=true`, `incidents_created=0`, `safety_score_id=null`, `risk_assessment_ids=[]`.
- **`replayed=true` does NOT mean the payload was identical.** No request fingerprint is stored — the project currently has no migration strategy (`Base.metadata.create_all` only), so adding a fingerprint column is deferred. A divergent-but-schema-valid payload is accepted as a replay. If payload equivalence must be enforced, a fingerprint/hash column plus migration strategy is required (team decision).
- `incidents_skipped_duplicates` has one consistent meaning in both live and replay responses: the number of payload incidents whose `event_key` already exists for the video or repeats within the payload. It is **not** a total incident count.

### `POST /api/v1/jobs/{job_id}/status`

Worker heartbeat for `status`, `stage`, `progress_pct` (0–100), `frames_processed`. Returns the same `JobDetailResponse` shape as `GET /api/v1/jobs/{job_id}`.

- Allowed transitions (provisional): `QUEUED → {QUEUED, RUNNING, FAILED, CANCELLED}`, `RUNNING → {RUNNING, FAILED, CANCELLED}`.
- `COMPLETED` cannot be set here — completion is owned by the results endpoint so results and job state commit atomically.
- Terminal jobs (`COMPLETED`/`FAILED`/`CANCELLED`) reject mutations with `409 JOB_INVALID_STATE`; repeating the exact current terminal status is an idempotent no-op.
- **Monotonicity:** `progress_pct` and `frames_processed` cannot decrease below their stored values → `409 JOB_INVALID_STATE`. Equal values are allowed (heartbeat idempotency). `stage` has no ordering enforcement (provisional).
- The job row is locked (`FOR UPDATE` on Postgres) before mutation, same caveat as above.
- Invalid values → `422 VALIDATION_ERROR`; missing job → `404 JOB_NOT_FOUND`.

## Open provisional decisions

- No auth yet — endpoints must not be publicly exposed before merge.
- `final_timestamp_sec` is accepted but has no DB column yet.
- Incident lifecycle `status` values are unvalidated free strings pending Member 4 confirmation.
- Replay cannot detect divergent payloads until a fingerprint column/migration exists.
- `progress_pct`/`frames_processed` monotonicity assumes a single worker per job; reprocessing workflows may need an explicit reset path (team decision).
- Detections bulk ingest is out of scope.
