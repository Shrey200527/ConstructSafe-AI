-- Store video-level safety intelligence diagnostics for each processing job.
ALTER TABLE processing_jobs
ADD COLUMN analysis_metadata JSON;