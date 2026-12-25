# ConstructSafe AI — Safety Analytics API

All `/api/v1/analytics/*` endpoints require an authenticated user JWT with one of the roles `ADMIN`, `SAFETY_OFFICER`, or `VIEWER` (`require_roles`). Unauthenticated requests return `401 UNAUTHORIZED`; wrong-role requests return `403 FORBIDDEN`. Log in via `POST /api/v1/auth/login` first. Never expose `WORKER_API_TOKEN` or `JWT_SECRET_KEY` in Vite/browser code.

## Endpoints

| Endpoint | Purpose |
| :--- | :--- |
| `GET /api/v1/analytics/summary` | Confirmed incident total, severity/event counts, latest & average **verified** safety scores, high-risk zone count, total assessments. |
| `GET /api/v1/analytics/trends?bucket=day\|week\|month` | UTC time-bucketed confirmed incident counts and coverage-verified safety score averages. |
| `GET /api/v1/analytics/event-types` | Confirmed incidents grouped by `event_type`. |
| `GET /api/v1/analytics/zone-risk?limit=20&offset=0` | Paginated per-zone confirmed incidents, latest safety score, and latest risk assessment. |
| `GET /api/v1/analytics/coverage` | Explicit counts of completed jobs, verified vs. withheld safety scores, and verified vs. `INSUFFICIENT_DATA` risk assessments. |

## Shared Query Parameters
- `date_from` (`YYYY-MM-DD`, UTC inclusive start)
- `date_to` (`YYYY-MM-DD`, UTC inclusive end; `date_to < date_from` returns `422`)
- `site_name` (joins `videos.site_name`)
- `video_id` (`UUID`)
- `zone_id` (supported on `summary`, `trends`, `event-types`, `zone-risk`)

## Data Integrity Rules
- Counts **confirmed incidents only** (`confirmation_status == 'CONFIRMED'`); raw frame detections are excluded.
- Safety scores marked `INSUFFICIENT_COVERAGE` (`score = NULL`) are withheld and **excluded from averages**.
- Risk assessments marked `INSUFFICIENT_DATA` (`risk_score = NULL`) remain withheld.
- Risk scores and safety scores are never merged.
- `ppe_compliance_available` is explicitly `false` until a verified total-worker denominator exists.

## Known Limitations
- Endpoints are JWT/RBAC-protected; there is no interim static admin token (`ADMIN_API_TOKEN` was removed — it had no consumer).
- Time-bucketing runs in Python over UTC timestamps to keep SQLite and PostgreSQL behavior identical.
