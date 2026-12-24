# ConstructSafe AI — Member 3 Frontend Video Upload & Job Integration Contract (DRAFT)

**Status:** Draft for Team Review (Not Frozen)  
**Owner:** Member 3 — Backend & Data Engineering  
**Consumer:** Member 4 — Frontend & Dashboard (`frontend/src/services/videoAnalysisService.js`, `frontend/src/components/video-analysis/VideoUploadPanel.jsx`)  
**Branch:** `feature/backend-api`  
**Base Commit:** `a9add2c` (`develop`)

> **Note:** Until this contract is approved by Member 4 and the endpoints are implemented, `VIDEO_ANALYSIS_INTEGRATION.uploadAvailable` in `frontend/src/services/videoAnalysisService.js` must remain `false`. This document proposes the contract only — no frontend files have been modified.

---

## 1. Compatibility With Existing Frontend Architecture

Current state in `frontend/src/services/videoAnalysisService.js` and `VideoUploadPanel.jsx`:
- Single-file selection via `<input type="file">` and drag-and-drop.
- Validates MIME prefix `video/` (`VIDEO_FILE_POLICY.acceptedMimePrefix`).
- Supports optional max file size configured via `VITE_VIDEO_MAX_FILE_SIZE_BYTES` (must match backend `MAX_VIDEO_UPLOAD_SIZE_BYTES`, default `104857600` bytes / 100 MiB in `.env.example`).
- Centralizes future HTTP calls inside `uploadRecordedVideo()` so UI components stay decoupled from API paths.

### Base URL & CORS Configuration
- Local backend base URL: `http://127.0.0.1:8000` (configurable via frontend env var, e.g., `VITE_API_BASE_URL`). **[PROPOSED — confirm with Member 4]**
- API version prefix: `/api/v1` (configured via `API_V1_PREFIX` in `.env.example`).
- Allowed dev CORS origins (configured via `CORS_ORIGINS` in `.env.example`):
  - `http://localhost:5173`
  - `http://127.0.0.1:5173`

---

## 2. File Validation Policy

| Constraint | Value | Notes |
|---|---|---|
| Accepted MIME types | `video/mp4`, `video/x-msvideo`, `video/avi`, `video/quicktime`, `video/x-matroska`, `video/webm` | Subset of browser `video/*`. Backend validates **both** Content-Type/extension and readable container metadata (`cv2`), not MIME header alone. **[PROPOSED — confirm final list with Member 1 & 4]** |
| Accepted extensions | `.mp4`, `.avi`, `.mov`, `.mkv`, `.webm` | Matches repository `.gitignore` video extensions plus `.webm`. |
| Maximum file size | Configurable via `MAX_VIDEO_UPLOAD_SIZE_BYTES` | Default in `.env.example`: `104857600` bytes (100 MiB). Set `VITE_VIDEO_MAX_FILE_SIZE_BYTES` to the same integer value once finalized. |
| Files per request | Exactly `1` | Matches `VideoUploadPanel.jsx` single-file preview policy. |

---

## 3. Standard Error Response Envelope

**[PROPOSED — confirm with Member 4]**  
All non-2xx responses from `/api/v1/*` return JSON in a consistent structure:

```json
{
  "error": {
    "code": "UNSUPPORTED_MEDIA_TYPE",
    "message": "Unsupported video format. Accepted formats: mp4, avi, mov, mkv, webm.",
    "details": {
      "received_content_type": "text/plain"
    }
  }
}
```

### Error Codes

| HTTP Status | `error.code` | When Returned |
|---|---|---|
| `400` | `INVALID_FILE` | Empty file, unreadable/corrupt video container, or missing filename. |
| `404` | `VIDEO_NOT_FOUND` | Unknown `video_id` on `GET /api/v1/videos/{video_id}`. |
| `404` | `JOB_NOT_FOUND` | Unknown `job_id` on `GET /api/v1/jobs/{job_id}`. |
| `413` | `FILE_TOO_LARGE` | File exceeds configured `MAX_VIDEO_UPLOAD_SIZE_BYTES`. |
| `415` | `UNSUPPORTED_MEDIA_TYPE` | MIME type or file extension is not in the accepted video list. |
| `422` | `VALIDATION_ERROR` | Missing `file` field or malformed UUID path parameter. |
| `500` | `INTERNAL_ERROR` | Unexpected server/storage failure (no internal paths or stack traces leaked). |

---

## 4. Endpoints

### 4.1 `POST /api/v1/videos` — Upload Recorded Video & Create Processing Job

Uploads a single recorded video using `multipart/form-data`, persists metadata in `videos`, creates an initial `processing_jobs` record with `status="QUEUED"`, and returns `202 Accepted`.

#### Request (`multipart/form-data`)

| Form Field | Type | Required | Description |
|---|---|---|---|
| `file` | Binary file (`File`) | **Yes** | Single recorded video file. |
| `site_name` | `string` | No | **[PROPOSED — confirm with Member 4]** Optional site label (max 150 chars). |

> **Frontend note:** Do **not** manually set the `Content-Type: multipart/form-data` header when using `fetch` with `FormData`; the browser automatically attaches the correct boundary.

#### Success Response — `202 Accepted`

```json
{
  "video_id": "550e8400-e29b-41d4-a716-446655440000",
  "job_id": "7c9e6679-7425-40de-944b-e07fc1f90ae7",
  "status": "QUEUED",
  "source_filename": "testing_video_1.mp4",
  "content_type": "video/mp4",
  "file_size_bytes": 18432910,
  "uploaded_at": "2026-12-24T08:00:00Z",
  "links": {
    "video": "/api/v1/videos/550e8400-e29b-41d4-a716-446655440000",
    "job": "/api/v1/jobs/7c9e6679-7425-40de-944b-e07fc1f90ae7"
  }
}
```

#### Field Notes
- `video_id`: Canonical UUID assigned by backend (replaces placeholder IDs).
- `job_id`: Canonical UUID for polling processing status.
- `status`: Always `"QUEUED"` on accepted upload.
- `links`: **[PROPOSED]** Relative API URLs to avoid hardcoding paths in UI components.

#### Error Examples

`413 Payload Too Large`:
```json
{
  "error": {
    "code": "FILE_TOO_LARGE",
    "message": "Video exceeds the maximum upload size of 104857600 bytes (100 MB).",
    "details": {
      "max_file_size_bytes": 104857600,
      "received_file_size_bytes": 142000512
    }
  }
}
```

`415 Unsupported Media Type`:
```json
{
  "error": {
    "code": "UNSUPPORTED_MEDIA_TYPE",
    "message": "Unsupported video format. Accepted formats: mp4, avi, mov, mkv, webm.",
    "details": {
      "received_content_type": "application/pdf",
      "accepted_extensions": [".mp4", ".avi", ".mov", ".mkv", ".webm"]
    }
  }
}
```

---

### 4.2 `GET /api/v1/videos/{video_id}` — Fetch Video Metadata & Summary

Returns persisted metadata for an uploaded video and its latest processing job summary.

#### Path Parameter
- `video_id` (`UUID`, required)

#### Success Response — `200 OK`

```json
{
  "video_id": "550e8400-e29b-41d4-a716-446655440000",
  "source_filename": "testing_video_1.mp4",
  "content_type": "video/mp4",
  "file_size_bytes": 18432910,
  "bbox_format": "xyxy_pixels",
  "duration_sec": 42.5,
  "frame_width": 480,
  "frame_height": 854,
  "fps": 30.0,
  "frame_count": 1275,
  "site_name": "North Ridge Tower",
  "uploaded_at": "2026-12-24T08:00:00Z",
  "latest_job": {
    "job_id": "7c9e6679-7425-40de-944b-e07fc1f90ae7",
    "status": "COMPLETED",
    "stage": "FINALIZING",
    "progress_pct": 100.0,
    "coverage_verified": false,
    "updated_at": "2026-12-24T08:01:18Z"
  },
  "summary": {
    "confirmed_incident_count": 0,
    "safety_score_status": "INSUFFICIENT_COVERAGE",
    "safety_score": null
  }
}
```

> **Note:** `summary` reflects Member 2's honesty rule: when `coverage_verified` is `false`, `safety_score` is `null` and `safety_score_status` is `"INSUFFICIENT_COVERAGE"` — the UI must not display `0` or invent a score. **[PROPOSED — confirm `summary` fields with Member 4]**

#### Error Example — `404 Not Found`

```json
{
  "error": {
    "code": "VIDEO_NOT_FOUND",
    "message": "Video '550e8400-e29b-41d4-a716-446655440000' was not found.",
    "details": {}
  }
}
```

---

### 4.3 `GET /api/v1/jobs/{job_id}` — Poll Processing Job Status

Returns the current execution state of a video-processing job.

#### Path Parameter
- `job_id` (`UUID`, required)

#### Job Status Values **[PROPOSED — confirm with Member 4]**

| Status | Terminal? | Meaning |
|---|---|---|
| `QUEUED` | No | Video accepted and waiting for worker execution. |
| `RUNNING` | No | Worker is actively processing the video. |
| `COMPLETED` | **Yes** | Pipeline finished and results (detections, confirmed incidents, safety score, risk assessments) were persisted. |
| `FAILED` | **Yes** | Pipeline stopped due to an error; see `error` object. |
| `CANCELLED` | **Yes** | Job was cancelled before completion. |

#### Optional Stage Values (`stage`)
`VALIDATING` → `DETECTING` → `SAFETY_ANALYSIS` → `PERSISTING` → `FINALIZING` (may be `null` while `QUEUED`).

#### Response — `200 OK` (In Progress)

```json
{
  "job_id": "7c9e6679-7425-40de-944b-e07fc1f90ae7",
  "video_id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "RUNNING",
  "stage": "SAFETY_ANALYSIS",
  "progress_pct": 62.5,
  "frames_processed": 796,
  "coverage_verified": false,
  "error": null,
  "result_summary": null,
  "created_at": "2026-12-24T08:00:00Z",
  "started_at": "2026-12-24T08:00:03Z",
  "completed_at": null,
  "updated_at": "2026-12-24T08:00:41Z"
}
```

#### Response — `200 OK` (Completed)

```json
{
  "job_id": "7c9e6679-7425-40de-944b-e07fc1f90ae7",
  "video_id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "COMPLETED",
  "stage": "FINALIZING",
  "progress_pct": 100.0,
  "frames_processed": 1275,
  "coverage_verified": false,
  "error": null,
  "result_summary": {
    "confirmed_incident_count": 0,
    "safety_score": {
      "score": null,
      "status": "INSUFFICIENT_COVERAGE",
      "score_version": "0.1-provisional"
    },
    "risk_status": "INSUFFICIENT_DATA"
  },
  "created_at": "2026-12-24T08:00:00Z",
  "started_at": "2026-12-24T08:00:03Z",
  "completed_at": "2026-12-24T08:01:18Z",
  "updated_at": "2026-12-24T08:01:18Z"
}
```

#### Response — `200 OK` (Failed)

```json
{
  "job_id": "7c9e6679-7425-40de-944b-e07fc1f90ae7",
  "video_id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "FAILED",
  "stage": "DETECTING",
  "progress_pct": 14.0,
  "frames_processed": 178,
  "coverage_verified": false,
  "error": {
    "code": "VIDEO_DECODE_FAILED",
    "message": "Unable to decode video stream at frame 178."
  },
  "result_summary": null,
  "created_at": "2026-12-24T08:00:00Z",
  "started_at": "2026-12-24T08:00:03Z",
  "completed_at": "2026-12-24T08:00:15Z",
  "updated_at": "2026-12-24T08:00:15Z"
}
```

---

## 5. Frontend Polling Instructions

1. After `POST /api/v1/videos` returns `202 Accepted`, store `video_id` and `job_id`.
2. Poll `GET /api/v1/jobs/{job_id}` every **2–3 seconds** while `status` is `QUEUED` or `RUNNING` (recommend simple backoff to 5s after ~30s for longer videos).
3. Stop polling immediately when `status` reaches a terminal state (`COMPLETED`, `FAILED`, or `CANCELLED`), or when the component unmounts (use `AbortController`).
4. Treat `progress_pct === null` as an indeterminate progress indicator (do not render `0%` unless the backend reports `0`).
5. On `COMPLETED`, fetch `GET /api/v1/videos/{video_id}` (and later, incident/score detail endpoints once published).
6. Display `INSUFFICIENT_COVERAGE` / `INSUFFICIENT_DATA` explicitly — never substitute `0` or `"safe"` when scores are `null`.
7. On transient network errors or `5xx` during polling, retry up to a small bounded limit (e.g., 3 consecutive failures) before showing a retryable UI error. On `404 JOB_NOT_FOUND`, stop polling immediately.

---

## 6. Questions Requiring Confirmation From Member 4

1. Confirm `VITE_API_BASE_URL` env var naming and local dev default (`http://127.0.0.1:8000`).
2. Confirm `POST /api/v1/videos` FormData field name (`file`) and whether `site_name` (or additional metadata such as shift/camera label) is needed at upload time.
3. Confirm whether `104857600` bytes (100 MiB) is the desired default upload limit for `VITE_VIDEO_MAX_FILE_SIZE_BYTES` and `MAX_VIDEO_UPLOAD_SIZE_BYTES`.
4. Confirm accepted video formats list (`.mp4`, `.avi`, `.mov`, `.mkv`, `.webm`) vs current `accept: 'video/*'`.
5. Confirm polling interval (2–3s with backoff) and whether `result_summary` / `latest_job` shapes give `VideoAnalysisPage` everything it needs before incident endpoints are added.
6. Confirm the standardized error envelope (`{ "error": { "code", "message", "details" } }`) matches how frontend services plan to surface API errors.
7. Confirm incident lifecycle `status` enum mapping against `dashboardData.js` labels (`Under review`, `Escalated`, `Needs review`, `Investigating`, `Resolved`).
