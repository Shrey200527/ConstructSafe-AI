-- ConstructSafe AI - baseline schema migration (core tables)
--
-- Creates the core application tables that predate the versioned migration
-- series: videos, zones, processing_jobs, detections, incidents,
-- risk_assessments, safety_scores.
--
-- Companion migrations: 001_create_users_table.sql (users),
-- 002_create_reports_table.sql (reports).
--
-- Generated from SQLAlchemy metadata (backend/app/db/models) targeting
-- PostgreSQL. Idempotent: CREATE TABLE/INDEX IF NOT EXISTS; safe to re-run.
-- Non-destructive: never drops or alters existing tables.
--
-- Apply order for a fresh database:
--   1. psql $DATABASE_URL -f backend/migrations/000_baseline_schema.sql
--   2. psql $DATABASE_URL -f backend/migrations/001_create_users_table.sql
--   3. psql $DATABASE_URL -f backend/migrations/002_create_reports_table.sql
--
-- For local development,  (create_all)
-- remains an acceptable bootstrap alternative - see docs/backend-setup.md.


CREATE TABLE IF NOT EXISTS videos (
	id UUID NOT NULL, 
	source_filename VARCHAR(255) NOT NULL, 
	storage_path TEXT NOT NULL, 
	content_type VARCHAR(100) NOT NULL, 
	file_size_bytes BIGINT NOT NULL, 
	duration_sec DOUBLE PRECISION, 
	frame_width INTEGER, 
	frame_height INTEGER, 
	fps DOUBLE PRECISION, 
	frame_count INTEGER, 
	bbox_format VARCHAR(32) DEFAULT 'xyxy_pixels' NOT NULL, 
	site_name VARCHAR(150), 
	uploaded_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	CONSTRAINT pk_videos PRIMARY KEY (id), 
	CONSTRAINT ck_videos_file_size_positive CHECK (file_size_bytes > 0), 
	CONSTRAINT ck_videos_duration_non_negative CHECK (duration_sec IS NULL OR duration_sec >= 0), 
	CONSTRAINT ck_videos_frame_width_positive CHECK (frame_width IS NULL OR frame_width > 0), 
	CONSTRAINT ck_videos_frame_height_positive CHECK (frame_height IS NULL OR frame_height > 0), 
	CONSTRAINT ck_videos_fps_positive CHECK (fps IS NULL OR fps > 0), 
	CONSTRAINT ck_videos_frame_count_non_negative CHECK (frame_count IS NULL OR frame_count >= 0)
);


CREATE TABLE IF NOT EXISTS zones (
	id UUID NOT NULL, 
	zone_id VARCHAR(100) NOT NULL, 
	name VARCHAR(150) NOT NULL, 
	zone_type VARCHAR(64) NOT NULL, 
	criticality VARCHAR(16) NOT NULL, 
	polygon JSONB NOT NULL, 
	site_name VARCHAR(150), 
	is_active BOOLEAN DEFAULT true NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	CONSTRAINT pk_zones PRIMARY KEY (id), 
	CONSTRAINT ck_zones_valid_criticality CHECK (criticality IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')), 
	CONSTRAINT uq_zones_zone_id UNIQUE (zone_id)
);


CREATE TABLE IF NOT EXISTS processing_jobs (
	id UUID NOT NULL, 
	video_id UUID NOT NULL, 
	status VARCHAR(32) DEFAULT 'QUEUED' NOT NULL, 
	stage VARCHAR(64), 
	progress_pct DOUBLE PRECISION, 
	coverage_verified BOOLEAN DEFAULT false NOT NULL, 
	frames_processed INTEGER DEFAULT '0' NOT NULL, 
	error_code VARCHAR(64), 
	error_message TEXT, 
	model_name VARCHAR(150), 
	model_version VARCHAR(150), 
	pipeline_version VARCHAR(64), 
	started_at TIMESTAMP WITH TIME ZONE, 
	completed_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	CONSTRAINT pk_processing_jobs PRIMARY KEY (id), 
	CONSTRAINT ck_processing_jobs_valid_status CHECK (status IN ('QUEUED', 'RUNNING', 'COMPLETED', 'FAILED', 'CANCELLED')), 
	CONSTRAINT ck_processing_jobs_progress_range CHECK (progress_pct IS NULL OR (progress_pct >= 0 AND progress_pct <= 100)), 
	CONSTRAINT ck_processing_jobs_frames_processed_non_negative CHECK (frames_processed >= 0), 
	CONSTRAINT fk_processing_jobs_video_id_videos FOREIGN KEY(video_id) REFERENCES videos (id) ON DELETE CASCADE
);


CREATE TABLE IF NOT EXISTS detections (
	id BIGSERIAL NOT NULL, 
	video_id UUID NOT NULL, 
	job_id UUID, 
	frame_index INTEGER NOT NULL, 
	timestamp_sec DOUBLE PRECISION NOT NULL, 
	class_raw VARCHAR(64) NOT NULL, 
	class_normalized VARCHAR(64) NOT NULL, 
	bbox_x1 DOUBLE PRECISION NOT NULL, 
	bbox_y1 DOUBLE PRECISION NOT NULL, 
	bbox_x2 DOUBLE PRECISION NOT NULL, 
	bbox_y2 DOUBLE PRECISION NOT NULL, 
	confidence DOUBLE PRECISION NOT NULL, 
	track_id VARCHAR(64), 
	extra_metadata JSONB NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	CONSTRAINT pk_detections PRIMARY KEY (id), 
	CONSTRAINT ck_detections_frame_index_non_negative CHECK (frame_index >= 0), 
	CONSTRAINT ck_detections_timestamp_non_negative CHECK (timestamp_sec >= 0), 
	CONSTRAINT ck_detections_bbox_x_order CHECK (bbox_x2 > bbox_x1), 
	CONSTRAINT ck_detections_bbox_y_order CHECK (bbox_y2 > bbox_y1), 
	CONSTRAINT ck_detections_confidence_range CHECK (confidence >= 0 AND confidence <= 1), 
	CONSTRAINT fk_detections_video_id_videos FOREIGN KEY(video_id) REFERENCES videos (id) ON DELETE CASCADE, 
	CONSTRAINT fk_detections_job_id_processing_jobs FOREIGN KEY(job_id) REFERENCES processing_jobs (id) ON DELETE SET NULL
);


CREATE TABLE IF NOT EXISTS incidents (
	id UUID NOT NULL, 
	source_incident_id VARCHAR(64), 
	video_id UUID NOT NULL, 
	job_id UUID, 
	zone_pk UUID, 
	zone_id VARCHAR(100), 
	event_key VARCHAR(255) NOT NULL, 
	event_type VARCHAR(64) NOT NULL, 
	track_id VARCHAR(64), 
	start_timestamp_sec DOUBLE PRECISION NOT NULL, 
	confirmed_timestamp_sec DOUBLE PRECISION NOT NULL, 
	duration_sec DOUBLE PRECISION NOT NULL, 
	severity VARCHAR(16) NOT NULL, 
	confidence DOUBLE PRECISION NOT NULL, 
	evidence_frame_index INTEGER, 
	evidence_storage_path TEXT, 
	explanation TEXT NOT NULL, 
	factors JSONB NOT NULL, 
	confirmation_status VARCHAR(32) DEFAULT 'CONFIRMED' NOT NULL, 
	status VARCHAR(32) DEFAULT 'OPEN' NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	CONSTRAINT pk_incidents PRIMARY KEY (id), 
	CONSTRAINT uq_incidents_video_event_key UNIQUE (video_id, event_key), 
	CONSTRAINT ck_incidents_start_timestamp_non_negative CHECK (start_timestamp_sec >= 0), 
	CONSTRAINT ck_incidents_confirmed_after_start CHECK (confirmed_timestamp_sec >= start_timestamp_sec), 
	CONSTRAINT ck_incidents_duration_non_negative CHECK (duration_sec >= 0), 
	CONSTRAINT ck_incidents_valid_severity CHECK (severity IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')), 
	CONSTRAINT ck_incidents_confidence_range CHECK (confidence >= 0 AND confidence <= 1), 
	CONSTRAINT ck_incidents_evidence_frame_non_negative CHECK (evidence_frame_index IS NULL OR evidence_frame_index >= 0), 
	CONSTRAINT fk_incidents_video_id_videos FOREIGN KEY(video_id) REFERENCES videos (id) ON DELETE CASCADE, 
	CONSTRAINT fk_incidents_job_id_processing_jobs FOREIGN KEY(job_id) REFERENCES processing_jobs (id) ON DELETE SET NULL, 
	CONSTRAINT fk_incidents_zone_pk_zones FOREIGN KEY(zone_pk) REFERENCES zones (id) ON DELETE SET NULL
);


CREATE TABLE IF NOT EXISTS risk_assessments (
	id UUID NOT NULL, 
	video_id UUID, 
	zone_pk UUID, 
	job_id UUID, 
	zone_ref VARCHAR(100) NOT NULL, 
	risk_level VARCHAR(32) NOT NULL, 
	risk_score DOUBLE PRECISION, 
	incident_count INTEGER DEFAULT '0' NOT NULL, 
	severity_weighted_count DOUBLE PRECISION, 
	contributors JSONB NOT NULL, 
	method VARCHAR(64) DEFAULT 'RULE_BASED_RECURRENT_RISK' NOT NULL, 
	coverage_verified BOOLEAN DEFAULT false NOT NULL, 
	window_start_sec DOUBLE PRECISION, 
	window_end_sec DOUBLE PRECISION, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	CONSTRAINT pk_risk_assessments PRIMARY KEY (id), 
	CONSTRAINT ck_risk_assessments_valid_risk_level CHECK (risk_level IN ('INSUFFICIENT_DATA', 'LOW', 'MEDIUM', 'HIGH')), 
	CONSTRAINT ck_risk_assessments_risk_score_matches_level CHECK ((risk_level = 'INSUFFICIENT_DATA' AND risk_score IS NULL AND severity_weighted_count IS NULL) OR (risk_level != 'INSUFFICIENT_DATA' AND risk_score IS NOT NULL AND severity_weighted_count IS NOT NULL)), 
	CONSTRAINT ck_risk_assessments_assessed_risk_requires_coverage CHECK (risk_level = 'INSUFFICIENT_DATA' OR coverage_verified), 
	CONSTRAINT ck_risk_assessments_risk_score_non_negative CHECK (risk_score IS NULL OR risk_score >= 0), 
	CONSTRAINT ck_risk_assessments_incident_count_non_negative CHECK (incident_count >= 0), 
	CONSTRAINT ck_risk_assessments_severity_weighted_non_negative CHECK (severity_weighted_count IS NULL OR severity_weighted_count >= 0), 
	CONSTRAINT ck_risk_assessments_window_start_non_negative CHECK (window_start_sec IS NULL OR window_start_sec >= 0), 
	CONSTRAINT ck_risk_assessments_window_order CHECK (window_end_sec IS NULL OR window_start_sec IS NULL OR window_end_sec >= window_start_sec), 
	CONSTRAINT fk_risk_assessments_video_id_videos FOREIGN KEY(video_id) REFERENCES videos (id) ON DELETE CASCADE, 
	CONSTRAINT fk_risk_assessments_zone_pk_zones FOREIGN KEY(zone_pk) REFERENCES zones (id) ON DELETE SET NULL, 
	CONSTRAINT fk_risk_assessments_job_id_processing_jobs FOREIGN KEY(job_id) REFERENCES processing_jobs (id) ON DELETE SET NULL
);


CREATE TABLE IF NOT EXISTS safety_scores (
	id UUID NOT NULL, 
	video_id UUID, 
	zone_pk UUID, 
	job_id UUID, 
	assessment_scope VARCHAR(32) NOT NULL, 
	scope_id VARCHAR(150), 
	score DOUBLE PRECISION, 
	status VARCHAR(32) NOT NULL, 
	coverage_verified BOOLEAN DEFAULT false NOT NULL, 
	incident_count INTEGER DEFAULT '0' NOT NULL, 
	component_penalties JSONB NOT NULL, 
	score_version VARCHAR(64) NOT NULL, 
	window_start_sec DOUBLE PRECISION, 
	window_end_sec DOUBLE PRECISION, 
	explanation TEXT NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	CONSTRAINT pk_safety_scores PRIMARY KEY (id), 
	CONSTRAINT ck_safety_scores_score_range CHECK (score IS NULL OR (score >= 0 AND score <= 100)), 
	CONSTRAINT ck_safety_scores_valid_status CHECK (status IN ('INSUFFICIENT_COVERAGE', 'CALCULATED')), 
	CONSTRAINT ck_safety_scores_score_matches_status CHECK ((status = 'INSUFFICIENT_COVERAGE' AND score IS NULL) OR (status = 'CALCULATED' AND score IS NOT NULL)), 
	CONSTRAINT ck_safety_scores_calculated_requires_coverage CHECK (status != 'CALCULATED' OR coverage_verified), 
	CONSTRAINT ck_safety_scores_incident_count_non_negative CHECK (incident_count >= 0), 
	CONSTRAINT ck_safety_scores_window_start_non_negative CHECK (window_start_sec IS NULL OR window_start_sec >= 0), 
	CONSTRAINT ck_safety_scores_window_order CHECK (window_end_sec IS NULL OR window_start_sec IS NULL OR window_end_sec >= window_start_sec), 
	CONSTRAINT fk_safety_scores_video_id_videos FOREIGN KEY(video_id) REFERENCES videos (id) ON DELETE CASCADE, 
	CONSTRAINT fk_safety_scores_zone_pk_zones FOREIGN KEY(zone_pk) REFERENCES zones (id) ON DELETE SET NULL, 
	CONSTRAINT fk_safety_scores_job_id_processing_jobs FOREIGN KEY(job_id) REFERENCES processing_jobs (id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS ix_processing_jobs_status ON processing_jobs (status);

CREATE INDEX IF NOT EXISTS ix_processing_jobs_video_id ON processing_jobs (video_id);

CREATE INDEX IF NOT EXISTS ix_detections_track_id ON detections (track_id);

CREATE INDEX IF NOT EXISTS ix_detections_video_frame ON detections (video_id, frame_index);

CREATE INDEX IF NOT EXISTS ix_detections_video_id ON detections (video_id);

CREATE INDEX IF NOT EXISTS ix_detections_job_id ON detections (job_id);

CREATE INDEX IF NOT EXISTS ix_incidents_video_id ON incidents (video_id);

CREATE INDEX IF NOT EXISTS ix_incidents_severity_status ON incidents (severity, status);

CREATE INDEX IF NOT EXISTS ix_incidents_track_id ON incidents (track_id);

CREATE INDEX IF NOT EXISTS ix_incidents_zone_pk ON incidents (zone_pk);

CREATE INDEX IF NOT EXISTS ix_incidents_zone_id ON incidents (zone_id);

CREATE INDEX IF NOT EXISTS ix_incidents_job_id ON incidents (job_id);

CREATE INDEX IF NOT EXISTS ix_incidents_status ON incidents (status);

CREATE INDEX IF NOT EXISTS ix_incidents_source_incident_id ON incidents (source_incident_id);

CREATE INDEX IF NOT EXISTS ix_incidents_severity ON incidents (severity);

CREATE INDEX IF NOT EXISTS ix_incidents_event_type ON incidents (event_type);

CREATE INDEX IF NOT EXISTS ix_risk_assessments_zone_pk ON risk_assessments (zone_pk);

CREATE INDEX IF NOT EXISTS ix_risk_assessments_job_id ON risk_assessments (job_id);

CREATE INDEX IF NOT EXISTS ix_risk_assessments_video_id ON risk_assessments (video_id);

CREATE INDEX IF NOT EXISTS ix_safety_scores_job_id ON safety_scores (job_id);

CREATE INDEX IF NOT EXISTS ix_safety_scores_zone_pk ON safety_scores (zone_pk);

CREATE INDEX IF NOT EXISTS ix_safety_scores_video_id ON safety_scores (video_id);
