# ConstructSafe AI — Member 3 API Contract Review Request

**Status:** DRAFT — Pending Team Review (Not Approved / Not Frozen)  
**From:** Member 3 — Backend & Data Engineering  
**Branch:** `feature/backend-api` (based on `develop` commit `a9add2c`)  
**Drafts to Review:**
- `docs/API-contracts/member3-backend-api-contract-draft.md`
- `docs/API-contracts/member3-frontend-integration-draft.md`

Hi team — before I implement PostgreSQL models, migrations, and FastAPI endpoints, please review the proposed API and data contracts above and reply on the open questions below. Nothing is merged, approved, or implemented yet.

---

## 1. Proposed API Endpoints & Key Response Fields

Existing root endpoints remain unchanged:
- `GET /` — API metadata
- `GET /health` — Health probe

Proposed `/api/v1` endpoints (all currently **draft**):

| Method & Path | Request | Key Response Fields |
|---|---|---|
| `POST /api/v1/videos` | `multipart/form-data` with required `file` (single video; `.mp4`, `.avi`, `.mov`, `.mkv`, `.webm`; proposed default limit `104857600` bytes / 100 MiB) and optional proposed `site_name` | `202 Accepted`: `video_id` (UUID), `job_id` (UUID), `status` (`"QUEUED"` — job status), `source_filename`, `content_type`, `file_size_bytes`, `uploaded_at`, `links` (`video`, `job`) |
| `GET /api/v1/videos/{video_id}` | Path param `video_id` (UUID) | `200 OK`: `video_id`, `source_filename`, `content_type`, `file_size_bytes`, `bbox_format`, `duration_sec`, `frame_width`, `frame_height`, `fps`, `frame_count`, `site_name`, `uploaded_at`, `latest_job`, `summary` (`confirmed_incident_count`, `safety_score_status`, `safety_score`) |
| `GET /api/v1/jobs/{job_id}` | Path param `job_id` (UUID) | `200 OK`: `job_id`, `video_id`, `status` (`QUEUED \| RUNNING \| COMPLETED \| FAILED \| CANCELLED`), `stage`, `progress_pct`, `frames_processed`, `coverage_verified`, `error`, `result_summary`, timestamps |

**Proposed error envelope (all non-2xx responses on `/api/v1/*`):**
```json
{ "error": { "code": "...", "message": "...", "details": {} } }
```

**Backend persistence rule:** Confirmed incidents only (`ConfirmedIncident.to_dict()`) are stored in `incidents` with `UNIQUE (video_id, event_key)`. Raw frame-level `CandidateEvent` objects are not persisted; raw frame detections are stored separately in `detections`.

**Honesty / coverage rule:** When `coverage_verified` is `false`, `safety_score` stays `null` (`INSUFFICIENT_COVERAGE`) and risk assessment stays `INSUFFICIENT_DATA`.

---

## 2. Questions for Member 2 (Safety Intelligence)

1. **`event_key` delimiters:** `ZoneEngine` / `ProximityEngine` use `|` while `PPEViolationEngine` uses `:` (with no `zone_id`), and `TemporalEventEngine` appends `|start={ts:.3f}`. Should keys be standardized, or should backend permanently treat `event_key` as an opaque unique string?
2. **`video_id` format:** Should backend pass its canonical UUID string as `video_id` into `SafetyIntelligencePipeline`, or also store a separate human-readable `video_code` (e.g., `VID_001`)?
3. **`confirmation_status` vs lifecycle `status`:** `SafetyScoreEngine` and `RecurringRiskEngine` filter by `confirmation_status` (default `"CONFIRMED"`), while `ConfirmedIncident.to_dict()` emits only `status: "OPEN"`. Please confirm keeping these as two separate columns/concepts.
4. **Incident ID mapping:** Confirm storing Member 2's temporary `incident_id` (`INC-...`) as `source_incident_id` while backend issues a canonical UUID primary key.
5. **Coverage verification criteria:** What exact condition should determine when backend passes `coverage_verified=true` to `pipeline.finalize(...)`?
6. **Sentinel `zone_id` values & `MACHINE_` prefix:** Confirm that `"ALL"` and `"UNASSIGNED"` in `RiskAssessment.zone_id` (and the `MACHINE_` prefix rule in `ProximityEngine`) will remain stable.
7. **Risk summary rollup:** `RecurringRiskEngine.assess(...)` returns a list (one entry per zone). What rollup should backend expose if a job summary includes a single `risk_status` value?

---

## 3. Questions for Member 4 (Frontend & Dashboard)

1. **Env vars & base URL:** Confirm `VITE_API_BASE_URL` (local default `http://127.0.0.1:8000`) and keeping `VIDEO_ANALYSIS_INTEGRATION.uploadAvailable = false` until endpoints are implemented and approved.
2. **Upload payload:** Confirm `FormData` field name `file`, whether `site_name` (or shift/camera fields) should be included at upload time, and whether `POST /api/v1/videos` returning top-level `status` (job status `"QUEUED"`) is clear — or if `job_status` is preferred.
3. **Upload limit & formats:** Confirm `104857600` bytes (100 MiB) for both `MAX_VIDEO_UPLOAD_SIZE_BYTES` and `VITE_VIDEO_MAX_FILE_SIZE_BYTES`, and confirm the restricted format list (`.mp4`, `.avi`, `.mov`, `.mkv`, `.webm`) vs current `accept: 'video/*'`.
4. **Video vs job summary shape:** Notice the two drafts currently use slightly different summary shapes (`GET /api/v1/videos/{video_id}` uses flat `summary.safety_score` / `safety_score_status`, while `GET /api/v1/jobs/{job_id}` uses nested `result_summary.safety_score.{score, status, score_version}` + `risk_status`). Which single shared shape do you prefer?
5. **Error envelope:** Confirm `{ "error": { "code", "message", "details" } }` works cleanly for `videoAnalysisService.js` error handling.
6. **Polling & progress:** Confirm polling every 2–3s (backoff to 5s after ~30s), stopping on `COMPLETED` / `FAILED` / `CANCELLED`, and treating `progress_pct: null` as indeterminate.
7. **Incident lifecycle labels:** Confirm mapping backend enum (`OPEN`, `UNDER_REVIEW`, `INVESTIGATING`, `ESCALATED`, `RESOLVED`, `DISMISSED`) to the UI labels currently shown in `dashboardData.js` (`Under review`, `Escalated`, `Needs review`, `Investigating`, `Resolved`).

---

## 4. Alignment Questions for Member 1 (Computer Vision & Tracking)

1. **Schema alignment:** Confirm whether `origin/feature/ai-inference-pipeline`'s `detection_schema_v1.json` (currently unmerged) will become the canonical export format, and whether `video_metadata` (`fps`, `frame_width`, `frame_height`, `duration`, `stride`) will be guaranteed on every export.
2. **`class` vs `class_name`:** `member2-safety-event-contract.md` says `class_name`, while `detection_adapter.py` reads `class`. Please confirm the final detection key name.
3. **`track_id` & model metadata:** Confirm persistent person `track_id` type (`int` vs `str`) and whether `model_name`, `model_version`, and `pipeline_version` will be emitted for persistence on `processing_jobs`.
4. **Accepted video formats:** Confirm which container formats/codecs the inference pipeline supports reliably (`.mp4`, `.avi`, `.mov`, `.mkv`, `.webm`).

---

## 5. Audit Notes to Resolve Before Freezing Drafts

The following minor issues were caught during self-review of both draft files and will be fixed once team feedback arrives:
- Add `video_code` column (or remove the reference in Section 2.1 of the backend draft) so Section 2.1 and Section 3.2 match.
- Unify `GET /api/v1/videos/{video_id}` `summary` and `GET /api/v1/jobs/{job_id}` `result_summary` into one consistent schema.
- Replace scalar `risk_status` in `result_summary` with either a defined rollup rule or per-zone summary counts.
- Clarify `progress_pct` calculation when `frame_stride > 1` (`frames_processed` may be less than total `videos.frame_count`).
- Align `100 MB` vs `100 MiB` wording in the `413` error message example.
- Handle empty/generic browser MIME types (e.g., `.mkv` reported as empty or `application/octet-stream` on Windows) carefully when validating uploads.
- Register FastAPI custom exception handlers so `422` / `HTTPException` responses match the `{ "error": { ... } }` envelope (FastAPI defaults to `{ "detail": ... }`).
- Explicitly document DB column `risk_assessments.zone_ref` → API JSON field `zone_id` mapping.
