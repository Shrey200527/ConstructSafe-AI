-- Store video-level safety intelligence diagnostics for each processing job.
-- PostgreSQL-idempotent (safe to re-run on Neon / PostgreSQL).
ALTER TABLE processing_jobs
ADD COLUMN IF NOT EXISTS analysis_metadata JSON;