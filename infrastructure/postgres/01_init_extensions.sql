-- CyberTrace AI - PostgreSQL Initial Container Bootstrap
-- Executed automatically ONLY on a fresh empty PostgreSQL volume.
-- Schema tables, constraints, and indexes are strictly managed by Alembic migrations.

CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS "citext";
