-- Migration 003: add `analysis_metadata` JSON column to processing_jobs.
--
-- Stores compact video-level safety-intelligence diagnostics produced by the
-- worker (tracking availability, behavior-analysis status, PPE observation
-- summary, limitations, frame dimensions, schema/bbox versions). Written by
-- backend/app/worker.py and returned by GET /api/v1/jobs/{job_id}.
--
-- Companion of 000_baseline_schema.sql (processing_jobs is created there
-- without this column). Apply AFTER 000-002 on databases created before the
-- column existed. `create_all` (backend/scripts/init_db.py) already includes
-- the column for fresh databases — this migration is for EXISTING databases.
--
-- Idempotent on PostgreSQL (ADD COLUMN IF NOT EXISTS). Safe to re-run.
-- Non-destructive: never drops or alters existing data.
--
-- Apply (PostgreSQL):
--   psql "$PGURL" -f backend/migrations/003_add_analysis_metadata_to_processing_jobs.sql
--
-- Apply (SQLite dev database):
--   sqlite3 constructsafe_dev.db \
--     "ALTER TABLE processing_jobs ADD COLUMN analysis_metadata JSON;"
-- (SQLite has no IF NOT EXISTS for ADD COLUMN; run only if the column is absent:
--   PRAGMA table_info(processing_jobs);)

ALTER TABLE processing_jobs
ADD COLUMN IF NOT EXISTS analysis_metadata JSON;
