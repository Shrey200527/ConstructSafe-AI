# ConstructSafe AI — Backend Setup & Operations

Member 3 scope: FastAPI backend, SQLAlchemy persistence, job lifecycle,
built-in inference worker, authentication/RBAC.

## Prerequisites

- Python **3.10** (the documented project environment; code must stay 3.10-compatible — do not use `datetime.UTC`, use `datetime.timezone.utc`).
- PostgreSQL for production-like runs; SQLite works for local development and tests.
- Node.js for the frontend (separate setup).

## Installation

```powershell
cd "D:\SEM 5\construction_safety\ConstructSafe-AI"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend/requirements.txt
# requirements.txt is a single file covering runtime + test/lint tools
# (pytest, httpx, ruff are included).
```

Runtime dependencies (`backend/requirements.txt`): FastAPI, uvicorn,
SQLAlchemy, psycopg (PostgreSQL driver), pydantic-settings, python-multipart,
PyJWT, argon2-cffi, fpdf2. Inference-only deps live in `ai/requirements-inference.txt`
(ultralytics/torch/opencv) — install them only in an isolated inference
environment; the backend does not import them.

## Environment variables

Copy `.env.example` to `.env` in the repo root. Required for a working
system:

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | `postgresql+psycopg://user:pass@host:5432/db` or `sqlite:///./constructsafe_dev.db` |
| `JWT_SECRET_KEY` | Strong random secret for user JWTs (fail-closed if unset) |
| `WORKER_API_TOKEN` | Shared secret for worker endpoints `POST /jobs/{id}/status` and `/results` (fail-closed if unset) |
| `AI_MODEL_WEIGHTS` | Path to the YOLO PPE checkpoint (`.pt`) — required for real inference |

Optional worker tuning: `WORKER_POLL_INTERVAL_SEC` (default 2.0),
`WORKER_OUTPUT_DIR` (`data/processed/jobs`),
`WORKER_STALE_JOB_TIMEOUT_SEC` (default 1800),
`WORKER_HEARTBEAT_INTERVAL_SEC` (default 15),
`AI_FRAME_STRIDE`, `AI_CONFIDENCE`, `AI_IMAGE_SIZE`, `AI_DEVICE`.

See `.env.example` for the full list. Never commit `.env`.

## Database initialization & migrations

**Production path — versioned SQL migrations** under `backend/migrations/`
(idempotent `CREATE TABLE IF NOT EXISTS`, safe to re-run, non-destructive):

`DATABASE_URL` uses SQLAlchemy's `postgresql+psycopg://` scheme, which `psql`
cannot parse. Convert it to a plain libpq URL first:

```powershell
# Convert postgresql+psycopg://user:pass@host:5432/db -> postgresql://...
$pgUrl = $env:DATABASE_URL -replace '^postgresql\+\w+://', 'postgresql://'

# Fresh PostgreSQL database — apply in order:
$pgUrl = $env:DATABASE_URL -replace '^postgresql\+\w+://', 'postgresql://'
psql $pgUrl -f backend/migrations/000_baseline_schema.sql
psql $pgUrl -f backend/migrations/001_create_users_table.sql
psql $pgUrl -f backend/migrations/002_create_reports_table.sql
psql $pgUrl -f backend/migrations/003_add_analysis_metadata_to_processing_jobs.sql
```

`003_add_analysis_metadata_to_processing_jobs.sql` adds
`processing_jobs.analysis_metadata` (worker safety-analysis diagnostics).
**Existing databases created before this column existed MUST apply it** —
without it, video upload fails at `db.refresh(job)` with
`no such column: processing_jobs.analysis_metadata` (surfaced as
"Failed to save uploaded video metadata"). All migrations are idempotent
(`IF NOT EXISTS`) and safe to re-run. For SQLite dev databases, either run
the documented `ALTER TABLE` in the migration file's header or simply
re-run `python backend/scripts/init_db.py`, which now also applies known
additive columns to existing tables.

(Alternatively set `PGHOST`/`PGPORT`/`PGUSER`/`PGPASSWORD`/`PGDATABASE` and run
`psql -f <file>` without a URL.)

`000_baseline_schema.sql` is generated from SQLAlchemy metadata (PostgreSQL
dialect) and covers `videos`, `zones`, `processing_jobs`, `detections`,
`incidents`, `risk_assessments`, `safety_scores`. Migrations 001/002 cover
`users` and `reports`. All statements use `IF NOT EXISTS`; there is no
Alembic and no down-migrations — changes are additive only.

**Development/bootstrap convenience** — `create_all`, not a migration tool:

```powershell
python backend/scripts/init_db.py
```

Works for both SQLite and PostgreSQL. Do **not** rely on it for production;
apply the SQL migration files there instead. For SQLite, `init_db.py` (or
letting the app create tables) is the normal path — the SQL files target
PostgreSQL syntax.

## Starting services (Windows PowerShell)

```powershell
# 1. API server (from repo root)
cd backend
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

# 2. Built-in worker (separate terminal, from repo root)
cd backend
python -m app.worker

# 3. First admin user (once, after migrations)
python backend/scripts/bootstrap_admin.py
```

## Authentication

- **Users:** `POST /api/v1/auth/login` returns a short-lived JWT (30 min default).
  Send it as `Authorization: Bearer <token>`. Roles: `ADMIN`,
  `SAFETY_OFFICER`, `VIEWER` — enforced per-endpoint via `require_roles`.
- **Worker:** internal worker calls and `submit_job_results.py` authenticate
  with the `X-Worker-Token: <WORKER_API_TOKEN>` header. Endpoints fail closed
  (503) when the token is unset.
- `ADMIN_API_TOKEN` was removed — it had no consumer; analytics endpoints use
  JWT RBAC (`docs/analytics-api.md`).
- **Demo mode (non-production only):** `DEMO_MODE=true` lets requests without
  a JWT act as a synthetic `SAFETY_OFFICER` (`DemoPrincipal`, `id=None`).
  It is rejected at startup when `APP_ENV=production`, never grants ADMIN,
  and does not bypass `WORKER_API_TOKEN`. Keep `DEMO_MODE=false` for real use.

## Uploading a video (authenticated)

```powershell
# Login and upload (ADMIN or SAFETY_OFFICER role required)
$login = Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/v1/auth/login `
  -ContentType 'application/json' -Body (@{email='admin@example.com'; password='...'} | ConvertTo-Json)
$headers = @{ Authorization = "Bearer $($login.access_token)" }

Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/v1/videos/upload `
  -Headers $headers -Form @{ file = Get-Item '.\site-video.mp4'; site_name = 'Site A' }
# -> creates video + QUEUED processing job; the worker picks it up.
```

## Retrieving results

```powershell
# Job status / result envelope
Invoke-RestMethod http://127.0.0.1:8000/api/v1/jobs/<job_id> -Headers $headers
# Incidents / safety score / risk assessments for a video
Invoke-RestMethod "http://127.0.0.1:8000/api/v1/videos/<video_id>/incidents" -Headers $headers
```

## External worker result submission

An out-of-process worker can submit finalized results instead of using the
built-in worker:

```powershell
python backend/scripts/submit_job_results.py --job-id <uuid> `
  --results results.json --worker-token $env:WORKER_API_TOKEN
```

Both paths persist through the **same** service:
`backend/app/services/job_result_persistence.py::persist_finalized_results`
(atomic transaction, `(video_id, event_key)` incident dedup, SafetyScore +
RiskAssessment persistence, job→COMPLETED only on success).

## Worker lifecycle & stale-job recovery

`QUEUED` → claim (`FOR UPDATE SKIP LOCKED` on Postgres + conditional
`UPDATE ... WHERE status='QUEUED'`) → `RUNNING` → `COMPLETED`/`FAILED`.

- While inference runs, a daemon thread refreshes the job's `updated_at`
  heartbeat every `WORKER_HEARTBEAT_INTERVAL_SEC`.
- Each poll cycle, `recover_stale_jobs()` re-queues `RUNNING` jobs whose
  heartbeat is older than `WORKER_STALE_JOB_TIMEOUT_SEC`, using a
  conditional update so concurrent workers cannot double-recover and active
  jobs are never reset. Recovered jobs restart from `QUEUED`; persistence is
  atomic per attempt and `(video_id, event_key)` dedup prevents duplicate
  incidents. Recovery is safe on SQLite and Postgres; Postgres row-locking
  behavior is implemented but verified only on SQLite in tests.
- Errors are sanitized before storage: absolute filesystem paths are
  stripped and messages capped at 500 chars; full details stay in logs.

See `docs/worker-architecture.md` for the full worker contract.

## Verification commands

```powershell
pytest backend/tests -v
pytest ai/tests/safety_intelligence -q
ruff check backend
pip check
cd frontend; npm run lint; npm run build; npm run test
```

## Known limitations

- Real-inference E2E requires `AI_MODEL_WEIGHTS` + a real video; verify
  separately — do not claim it from mocked tests.
- PostgreSQL concurrency (`FOR UPDATE SKIP LOCKED`) is implemented but only
  exercised on SQLite in the test suite.
- Evidence preview frames are written to disk but not yet served by an API.
- Migrations are additive-only SQL files; no Alembic, no down-migrations.
