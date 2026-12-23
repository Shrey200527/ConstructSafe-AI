# ConstructSafe AI — Frontend

The ConstructSafe AI frontend provides a dashboard for visualizing construction-site safety intelligence, incident information, and video-analysis workflows.

## Technology Stack

- React
- Vite
- JavaScript
- CSS

## Prerequisites

- Node.js (compatible with the project's Vite version)
- npm

## Setup

Navigate to the frontend directory:

```bash
cd frontend
```

Install dependencies:

```bash
npm ci
```

## Run Development Server

```bash
npm run dev
```

Open the local URL displayed in the terminal.

## Production Build

```bash
npm run build
```

## Lint

```bash
npm run lint
```

## Current Implementation Status

The dashboard currently uses illustrative demonstration data.

Implemented:
- Dashboard overview and metric cards
- Safety trend visualization
- Incident listing
- Severity distribution
- Site operations summary
- Video selection interface
- Preliminary video metadata validation

Pending:
- Backend API integration
- Actual video upload and processing
- Processing status and progress retrieval
- Incident and analysis results from backend services
- Live dashboard data

The video upload workflow will be connected after the backend API contracts are finalized.

**Note:** Demonstration metrics and incidents must not be interpreted as actual construction-site safety results.