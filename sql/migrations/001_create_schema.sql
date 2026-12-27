CREATE SCHEMA IF NOT EXISTS datarefine;

CREATE TABLE IF NOT EXISTS datarefine.schema_migrations (
    version TEXT PRIMARY KEY,
    checksum_sha256 TEXT NOT NULL CHECK (checksum_sha256 ~ '^[0-9a-f]{64}$'),
    applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
