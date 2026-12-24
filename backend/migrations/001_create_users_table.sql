-- Non-destructive migration 001: create `users` table for RBAC authentication.
-- Compatible with PostgreSQL and SQLite. Does NOT modify or drop existing tables.

-- UPGRADE
CREATE TABLE IF NOT EXISTS users (
    id VARCHAR(36) PRIMARY KEY,
    full_name VARCHAR(150) NOT NULL,
    email VARCHAR(255) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(32) NOT NULL CHECK (role IN ('ADMIN', 'SAFETY_OFFICER', 'VIEWER')),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    last_login_at TIMESTAMP WITH TIME ZONE NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE UNIQUE INDEX IF NOT EXISTS ix_users_email ON users (email);
CREATE INDEX IF NOT EXISTS ix_users_role ON users (role);

-- DOWNGRADE (manual rollback — run only if reverting auth feature)
-- DROP INDEX IF EXISTS ix_users_role;
-- DROP INDEX IF EXISTS ix_users_email;
-- DROP TABLE IF EXISTS users;
