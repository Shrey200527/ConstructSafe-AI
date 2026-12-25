-- Additive migration: create reports metadata table without modifying existing tables.
-- Safe to run on SQLite and PostgreSQL.

CREATE TABLE IF NOT EXISTS reports (
    id UUID PRIMARY KEY,
    report_type VARCHAR(40) NOT NULL CHECK (
        report_type IN (
            'SAFETY_SUMMARY',
            'INCIDENT_ANALYSIS',
            'ZONE_RISK_ASSESSMENT',
            'VIDEO_PROCESSING'
        )
    ),
    output_format VARCHAR(8) NOT NULL CHECK (output_format IN ('PDF', 'CSV')),
    title VARCHAR(200) NOT NULL,
    status VARCHAR(20) NOT NULL CHECK (status IN ('COMPLETED', 'FAILED')),
    filters JSON NOT NULL,
    storage_filename VARCHAR(255),
    content_type VARCHAR(100),
    file_size_bytes INTEGER CHECK (file_size_bytes IS NULL OR file_size_bytes >= 0),
    record_count INTEGER NOT NULL DEFAULT 0 CHECK (record_count >= 0),
    coverage_status VARCHAR(64) NOT NULL DEFAULT 'NO_DATA',
    error_message VARCHAR(500),
    generated_by_user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMP WITH TIME ZONE
);

CREATE INDEX IF NOT EXISTS ix_reports_report_type ON reports (report_type);
CREATE INDEX IF NOT EXISTS ix_reports_output_format ON reports (output_format);
CREATE INDEX IF NOT EXISTS ix_reports_status ON reports (status);
CREATE INDEX IF NOT EXISTS ix_reports_generated_by_user_id ON reports (generated_by_user_id);
CREATE INDEX IF NOT EXISTS ix_reports_created_at ON reports (created_at);
