# ConstructSafe AI — Safety Analytics API

All `/api/v1/analytics/*` endpoints require `require_admin_auth` (`X-Admin-Token` or `Authorization: Bearer <ADMIN_API_TOKEN>`). They fail closed with `503 ADMIN_AUTH_NOT_CONFIGURED` if unset and `401 UNAUTHORIZED` if invalid. Never expose `ADMIN_API_TOKEN` or `WORKER_API_TOKEN` in Vite/browser code.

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
- Replace interim `ADMIN_API_TOKEN` with user session / JWT RBAC before connecting browser requests directly.
- Time-bucketing runs in Python over UTC timestamps to keep SQLite and PostgreSQL behavior identical.
