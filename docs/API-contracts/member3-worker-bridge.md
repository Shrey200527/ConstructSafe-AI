# Member 3 — Worker Bridge Contract (PROVISIONAL)

Status: **PROVISIONAL — AUTH REQUIRED BEFORE PRODUCTION/MERGE**
Owner: Member 3 (Backend & Data Engineering)
Audience: Member 1 (inference pipeline), Member 2 (safety intelligence), orchestrator owner (TBD)

This document describes the missing link between the AI pipeline and the
backend: the **worker/orchestrator** that turns a stored video into
persisted incidents, safety scores, and risk assessments.

## Intended end-to-end workflow

1. User uploads a video via `POST /api/v1/videos` → backend stores the
   file under `VIDEO_UPLOAD_DIR` and creates a `QUEUED` `ProcessingJob`.
2. A worker discovers the job, locates the stored video, and marks the
   job `RUNNING` via `POST /api/v1/jobs/{job_id}/status`.
3. Member 1's pipeline (`ai/src/pipeline.py`, currently on
   `feature/ai-pipeline-hardening`, **not merged**) produces
   `detections.json` (schema_version `1.0`: `frames[].detections[]` with
   `class_id`, `bbox_xyxy`, `confidence`, `track_id`, plus
   `video_metadata` and `model`).
4. Member 2's `process_detection_export()`
   (`ai/src/safety_intelligence/real_detection_workflow.py`, on
   `develop`) consumes that export and returns an `assessment` equal to
   `SafetyIntelligencePipeline.finalize()`:
   `{video_id, incidents[], safety_score, risk_assessments[]}`.
5. The worker submits `POST /api/v1/jobs/{job_id}/results` with the
   envelope `{coverage_verified, frames_processed, result: <finalize()>}`.
   `finalize()` does **not** emit `coverage_verified` or
   `frames_processed`; the worker must supply them truthfully.
   `real_detection_workflow.py` currently hard-codes
   `coverage_verified=False`.
6. Backend persists incidents + score + risk atomically and marks the job
   `COMPLETED`. The frontend polls `GET /api/v1/jobs/{job_id}` and reads
   `GET /api/v1/incidents`.

## What exists today

| Component | Status |
|---|---|
| `POST /api/v1/videos` upload + job creation | Implemented, tested, merged |
| `POST /api/v1/jobs/{id}/status` worker heartbeat | Implemented `[PROVISIONAL]` |
| `POST /api/v1/jobs/{id}/results` ingestion | Implemented `[PROVISIONAL]` |
| Member 1 detection pipeline (`ai/src/pipeline.py`) | On `feature/ai-pipeline-hardening`, unmerged; CLI-only (`run_pipeline_entry.py`), writes `detections.json` to an output dir |
| Member 2 `process_detection_export()` | On `develop`; pure function, no I/O |
| Worker/orchestrator | **MISSING** — nothing connects steps 2–5 |
| Job discovery endpoint | **MISSING** — there is no `GET /api/v1/jobs?status=QUEUED` list endpoint |

## Missing component (decision required)

A server-side worker must be built and owned by the team. Two viable
shapes:

* **Pull worker:** polls the DB (or a future `GET /jobs?status=QUEUED`
  endpoint — API addition needs team approval) for `QUEUED` jobs, reads
  `ProcessingJob.video_id` → `Video.storage_path` directly from the
  database (the API intentionally does not expose `storage_path`), runs
  Member 1 → Member 2, then POSTs results.
* **Push worker:** invoked with an explicit `job_id` (e.g. by an external
  scheduler or manual trigger), same pipeline.

The worker must NOT run in the browser: `/status` and `/results` are
worker-only, currently unauthenticated, and must gain authentication
before any non-local exposure.

## Backend-provided adapter (this branch)

`backend/scripts/submit_job_results.py` is a thin, backend-owned CLI that
POSTs a finalize()-shaped JSON file to `/api/v1/jobs/{job_id}/results`:

```powershell
# Bare finalize() output — envelope fields supplied explicitly
python backend/scripts/submit_job_results.py `
    --job-id <uuid> --file finalize_output.json `
    --coverage-unverified --frames-processed 200

# Full JobResultsRequest envelope — submitted verbatim
python backend/scripts/submit_job_results.py `
    --job-id <uuid> --file results_envelope.json
```

It performs no AI work and invents no data; `coverage_verified` and
`frames_processed` must come from the worker truthfully. Options:
`--api-base` (default `http://127.0.0.1:8000`).

## Database initialization (this branch)

`backend/scripts/init_db.py` creates all tables via
`Base.metadata.create_all` — idempotent, non-destructive, dev-only. It is
not a migration framework; see its docstring.

```powershell
python backend/scripts/init_db.py
```

## Outstanding decisions for the team

1. Who owns the worker/orchestrator component?
2. Should a `GET /api/v1/jobs?status=QUEUED` discovery endpoint be added?
   (API surface change — requires approval.)
3. Authentication mechanism for `/status` and `/results` before merge to
   `main` or any shared environment.
4. Merge order: Member 1's pipeline branch must land before the worker can
   run the real detection stage.
