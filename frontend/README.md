# ConstructSafe AI — Frontend

Web dashboard for **ConstructSafe AI**, a construction site safety intelligence platform built with **React 19** and **Vite 8**.

## Architecture

- **Pages (`src/pages/`):**
  - `DashboardPage.jsx` — Overview with live confirmed incident count/list (`GET /api/v1/incidents`), inline detail panel with retry, and clearly labeled `DEMO` sample metrics/trends.
  - `VideoAnalysisPage.jsx` — Recorded video upload (`POST /api/v1/videos` with optional `site_name`), format/size validation (`.mp4`, `.avi`, `.mov`, `.mkv`, `.webm`, default `100 MiB`), job polling (`GET /api/v1/jobs/{job_id}`), retry controls, and persisted result summary (`GET /api/v1/videos/{video_id}`).
  - `IncidentCenterPage.jsx` — Read-only confirmed incident explorer with server-side filters (`severity`, `event_type`, `status`, `video_id`), client-side UUID validation, pagination (`limit`/`offset`), and detail panel.
  - `ZoneConfigurationPage.jsx` — Integration-ready UI foundation with `ZoneForm` (create/edit validation, dirty-state & navigation guards) and standalone normalized `[0, 1]` `ZonePolygonEditor`.
  - `SafetyAnalyticsPage.jsx` — Integration-ready UI foundation with native SVG trend charts, event-type distribution, zone risk table, and strict `INSUFFICIENT_COVERAGE` / `INSUFFICIENT_DATA` withheld-score safeguards.
  - `ReportsPage.jsx` — Integration-ready UI foundation with report configuration, history table, and download URL scheme validation (`isSafeDownloadUrl`).
  - `SettingsPage.jsx` — Shared backend health status (`GET /health`), read-only upload constraints, and honest service availability overview.
- **Components (`src/components/`):** Modular folders for `layout`, `dashboard`, `video-analysis`, `incidents`, `zones`, `analytics`, `reports`, and `settings`.
- **Services (`src/services/`):**
  - `videoAnalysisService.js` — Single API boundary for health, video upload, job status, video details, and confirmed incidents.
  - `dashboardData.js` — Clearly labeled illustrative `DEMO` data used only for sample widgets and fallback on dashboard fetch failure.
- **Tests (`src/test/`):** 14 Vitest + React Testing Library test files covering services, geometry validation, forms, security URL checks, page states, and navigation guards.

## Technology Stack

- **UI:** React 19, CSS custom properties (design tokens in `src/index.css` & `src/App.css`)
- **Build:** Vite 8 (`@vitejs/plugin-react`)
- **Linting:** ESLint 10 (`eslint-plugin-react-hooks`, `eslint-plugin-react-refresh`)
- **Testing:** Vitest 5, `@vitest/coverage-v8`, jsdom 29, React Testing Library 16, `user-event`, `jest-dom`

## Getting Started

```bash
cd frontend
npm install
npm run dev
```

The development server runs at `http://localhost:5173` (CORS in the FastAPI backend allows `localhost:5173` and `127.0.0.1:5173`).

## Environment Variables

Configure via `.env` (optional; defaults shown):

| Variable | Default | Description |
| :--- | :--- | :--- |
| `VITE_API_BASE_URL` | `http://127.0.0.1:8000` | Base URL for the ConstructSafe AI FastAPI backend. |
| `VITE_VIDEO_MAX_FILE_SIZE_BYTES` | `104857600` (100 MiB) | Optional positive integer override for frontend video upload size validation. |

## Scripts

```bash
npm run dev            # Start Vite dev server
npm run build          # Production build to dist/
npm run preview        # Preview production build locally
npm run lint           # Run ESLint across the frontend
npm test               # Run Vitest test suite
npm run test:watch     # Run Vitest in watch mode
npm run test:coverage  # Run Vitest with V8 coverage report (written to coverage/)
```

## Backend API Dependencies

Currently connected FastAPI endpoints:
- `GET /health`
- `POST /api/v1/videos`
- `GET /api/v1/videos/{video_id}`
- `GET /api/v1/jobs/{job_id}`
- `GET /api/v1/incidents`
- `GET /api/v1/incidents/{incident_id}`

## Current Implementation Limitations

- **API-pending modules:** Zone Configuration CRUD, Safety Analytics aggregations, Reports generation/download, uploaded video/job history lists, and incident mutation workflows (`PATCH`) are not yet implemented in the backend. Those views intentionally display honest `Awaiting API` states without mock persistence or fabricated live results.
- **No automated worker status endpoint:** Reachability of `GET /health` confirms FastAPI is up, not that an AI processing worker is running.
- **No authentication / authorization:** Auth is not yet implemented on the frontend or backend.
- **Client-side view state:** Navigation currently uses React state rather than URL routing (refresh resets to `Overview`).
- **No PPE compliance ratio:** Violation counts are not converted into compliance percentages because total worker counts are not provided by the current backend schema.
