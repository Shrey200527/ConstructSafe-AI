# ConstructSafe AI — Shared Team Development Setup

ConstructSafe AI uses a **shared cloud development architecture** with **no local PostgreSQL installation required**. Each teammate runs the React frontend, FastAPI backend, and (when testing AI inference) the processing worker locally, all connected to the same Neon development branch and private Neon Object Storage bucket.

> **Never commit `.env`, `frontend/.env.local`, database files (`*.db`), credentials, or model weights.**

---

## 1. Clone the branch

```powershell
git clone https://github.com/Shrey200527/ConstructSafe-AI.git
cd ConstructSafe-AI
git checkout feature/temporary-demo-mode
```

## 2. Install backend dependencies

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend/requirements.txt
```

## 3. Install frontend dependencies

```powershell
cd frontend
npm install
cd ..
```

## 4. Configure local `.env` (no secrets committed)

Copy `.env.example` to `.env` in the repository root:

```powershell
Copy-Item .env.example .env
```

Set the shared **development** values (obtain credentials privately from the team lead or via `neon env pull` for branch `br-blue-field-bsjqo7ga` — **never** use production credentials):

```env
APP_ENV="development"
DATABASE_URL="postgresql+psycopg://<USER>:<PASSWORD>@<DEV_POOLED_HOST>/neondb?sslmode=require"
STORAGE_BACKEND="neon"
NEON_STORAGE_BUCKET="constructsafe-ai"
AWS_ENDPOINT_URL_S3="<NEON_BRANCH_S3_ENDPOINT>"
AWS_REGION="ap-southeast-1"
AWS_ACCESS_KEY_ID="<BRANCH_ACCESS_KEY_ID>"
AWS_SECRET_ACCESS_KEY="<BRANCH_SECRET_ACCESS_KEY>"
STORAGE_PRESIGNED_URL_EXPIRES_SEC=3600
DEMO_MODE=true
```

For offline unit testing, keep `STORAGE_BACKEND="local"` and use an isolated SQLite URL (`sqlite:///./constructsafe_dev.db`).

## 5. Configure frontend environment

Create `frontend/.env.local`:

```env
VITE_API_BASE_URL=http://127.0.0.1:8000
VITE_DEMO_MODE=true
VITE_VIDEO_MAX_FILE_SIZE_BYTES=104857600
```

Do **not** put Neon database URLs or AWS storage credentials in any `VITE_*` variable.

## 6. Start FastAPI backend

```powershell
cd backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Development CORS allows `localhost` and `127.0.0.1` across Vite dev ports (e.g., `5173`, `5174`). Production CORS remains strictly explicit via `CORS_ORIGINS`.

## 7. Start React frontend

In a second terminal:

```powershell
cd frontend
npm run dev
```

Open `http://127.0.0.1:5173/` (or the port printed by Vite).

## 8. Start the AI processing worker (only when processing uploaded videos)

In a third terminal (requires configured YOLO weights via `AI_MODEL_WEIGHTS` in `.env`):

```powershell
cd backend
..\.venv\Scripts\python.exe -m app.worker
```

The worker uses PostgreSQL row-level locking (`SELECT ... FOR UPDATE SKIP LOCKED`) with conditional `UPDATE ... WHERE status = 'QUEUED'`, so multiple teammates can safely connect to the shared Neon database without double-processing the same job.

## 9. Verify your connection

1. Check backend health: open `http://127.0.0.1:8000/health` → expect `{"status": "healthy", ...}`.
2. Open the dashboard at `http://127.0.0.1:5173/` → confirm Overview, Video Analysis, Zone Configuration, Safety Analytics, and Reports load shared records from Neon.
3. Run regression tests locally:
   - Backend: `DEMO_MODE=false STORAGE_BACKEND=local .\.venv\Scripts\python.exe -m pytest backend\tests -q`
   - Frontend: `cd frontend; npm test; npm run lint; npm run build`

## 10. Unified Dashboard & Data Integrity Notes

- **Single unified dashboard** — no separate Real Mode / Demo Mode dashboards.
- Empty sections in `DEMO_MODE` display clearly labelled `DEMO DATA` without mixing synthetic numbers into live KPIs or safety scores.
- Insufficient AI evidence withholds safety scores (`INSUFFICIENT_COVERAGE`) rather than fabricating scores or treating raw detections as confirmed incidents.
