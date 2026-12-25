# ConstructSafe AI — Worker Architecture & Operations

## Overview

The background worker (`backend/app/worker.py`) is an independent, single-process service that bridges FastAPI video uploads to the existing YOLO + ByteTrack inference pipeline (`ai/src/pipeline.py`) and Safety Intelligence workflow (`ai/src/safety_intelligence/real_detection_workflow.py`).

It deliberately runs **outside** FastAPI HTTP requests (no `BackgroundTasks` for lengthy video inference) and never holds database locks while AI inference executes.

## Job Lifecycle

```
POST /api/v1/videos
        │
        ▼
  [QUEUED] ──► claim_next_queued_job() (FOR UPDATE SKIP LOCKED on PostgreSQL)
        │
        ▼
  [RUNNING] stage=CLAIMED  (DB lock released before inference)
        │
        ├── stage=DETECTING        ──► ai.src.pipeline.process_video()
        ├── stage=SAFETY_ANALYSIS  ──► process_detection_export(active_zones)
        ├── stage=PERSISTING       ──► atomic single-transaction DB write
        │
        ▼
  [COMPLETED]  (or [FAILED] with error_code + sanitized error_message)
```

## Worker Endpoint Authentication

`POST /api/v1/jobs/{job_id}/status` and `POST /api/v1/jobs/{job_id}/results` are protected by `require_worker_token` (`backend/app/core/auth.py`):

- Configured via `WORKER_API_TOKEN` environment variable.
- Fails **closed**: returns `503 WORKER_AUTH_NOT_CONFIGURED` if `WORKER_API_TOKEN` is unset.
- Accepts `X-Worker-Token: <token>` or `Authorization: Bearer <token>`.
- Verified in constant time using `secrets.compare_digest`.
- Returns `401 UNAUTHORIZED` for missing or invalid tokens. Never logs secrets.

## Environment Variables

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `WORKER_API_TOKEN` | `""` | Required shared secret for `/status` and `/results` endpoints. |
| `WORKER_POLL_INTERVAL_SEC` | `2.0` | Delay between queue polls when idle. |
| `WORKER_OUTPUT_DIR` | `data/processed/jobs` | Per-job output directory for `detections.json`, `annotated.mp4`, and preview frames. |
| `WORKER_STALE_JOB_TIMEOUT_SEC` | `1800.0` | A `RUNNING` job with no `updated_at` heartbeat for this long is re-queued (crash recovery). |
| `WORKER_HEARTBEAT_INTERVAL_SEC` | `15.0` | Interval at which the worker refreshes `updated_at` during inference. |
| `AI_MODEL_WEIGHTS` | `""` | Path to YOLO PPE checkpoint (`.pt`). Required for real inference. |
| `AI_FRAME_STRIDE` | `1` | Frame sampling stride (`>= 1`). |
| `AI_CONFIDENCE` | `0.25` | Detection confidence threshold `(0, 1]`. |
| `AI_IMAGE_SIZE` | `640` | YOLO inference image size. |
| `AI_DEVICE` | `""` | Optional PyTorch device (`cpu`, `0`, etc.). |

## Running Backend and Worker

From the `backend/` directory:

```powershell
# Terminal 1 — FastAPI backend
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

# Terminal 2 — Background video-processing worker
python -m app.worker
```

Stop the worker cleanly with `Ctrl+C` (`SIGINT`) or `SIGTERM`; it finishes the current job before exiting.

## Failure & Reliability Behavior

- **Missing / invalid video path:** Job fails cleanly with `VIDEO_FILE_MISSING` or `INVALID_VIDEO_PATH`.
- **Missing model weights:** Job fails cleanly with `MODEL_WEIGHTS_NOT_CONFIGURED`.
- **AI pipeline / persistence error:** Transaction rolls back completely (zero partial rows); job marked `FAILED` with `PIPELINE_FAILED` and a sanitized `error_message` (absolute filesystem paths are stripped; full details stay in worker logs).
- **Stale RUNNING recovery:** Each poll cycle calls `recover_stale_jobs()`. A `RUNNING` job whose `updated_at` is older than `WORKER_STALE_JOB_TIMEOUT_SEC` is conditionally re-queued (`UPDATE ... WHERE status='RUNNING' AND updated_at < cutoff`), so concurrent workers cannot double-recover and freshly heartbeating jobs are never touched. While inference runs, a daemon thread refreshes `updated_at` every `WORKER_HEARTBEAT_INTERVAL_SEC`, so long videos are not falsely recovered. Re-queued jobs restart from `QUEUED`; because persistence is atomic per attempt, a crashed attempt left no partial rows, and `(video_id, event_key)` dedup prevents duplicate incidents.
- **Insufficient coverage:** `real_detection_workflow.process_detection_export()` emits `coverage_verified=False`, preserving `SafetyScore.status = 'INSUFFICIENT_COVERAGE'` (`score = NULL`) and `RiskAssessment.risk_level = 'INSUFFICIENT_DATA'`.
- **Duplicate protection:** Conditional `UPDATE ... WHERE status = 'QUEUED'` on claim + `(video_id, event_key)` deduplication on incident insert.
- **Shared persistence:** Both the built-in worker and `POST /api/v1/jobs/{job_id}/results` persist results through `backend/app/services/job_result_persistence.py::persist_finalized_results` — one implementation, no drift.

## Known Limitations

- Single-process sequential worker (ByteTrack resets a shared ID allocator across jobs).
- SQLite ignores `SELECT ... FOR UPDATE SKIP LOCKED` (atomic conditional `UPDATE` prevents double-claiming in tests).
- No automatic retry queue or dead-letter queue for failed jobs in V1.
- Evidence preview JPGs written to `WORKER_OUTPUT_DIR/{job_id}/sample_frames/` are not yet served by a FastAPI endpoint.
- Read/upload endpoints require a user JWT (`POST /api/v1/auth/login`); worker endpoints require `X-Worker-Token`. `ADMIN_API_TOKEN` is reserved config with no current consumer — do not rely on it.
- Stale-job recovery uses `updated_at` as the heartbeat; PostgreSQL `FOR UPDATE` locking semantics are implemented but verified only on SQLite in tests.
