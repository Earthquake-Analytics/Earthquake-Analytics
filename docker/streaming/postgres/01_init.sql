CREATE SCHEMA IF NOT EXISTS streaming;

CREATE TABLE IF NOT EXISTS streaming.event_ingest_staging (
    spark_batch_id BIGINT NOT NULL,
    event_id TEXT NOT NULL,
    origin_time_utc TIMESTAMPTZ NOT NULL,
    source_updated_at_utc TIMESTAMPTZ NOT NULL,
    ingested_at_utc TIMESTAMPTZ NOT NULL,
    magnitude DOUBLE PRECISION,
    depth_km DOUBLE PRECISION,
    latitude DOUBLE PRECISION NOT NULL,
    longitude DOUBLE PRECISION NOT NULL,
    place TEXT,
    source TEXT NOT NULL,
    is_synthetic BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE INDEX IF NOT EXISTS event_ingest_staging_batch_event_idx
    ON streaming.event_ingest_staging (spark_batch_id, event_id);

CREATE TABLE IF NOT EXISTS streaming.earthquake_events_live (
    event_id TEXT PRIMARY KEY,
    origin_time_utc TIMESTAMPTZ NOT NULL,
    source_updated_at_utc TIMESTAMPTZ NOT NULL,
    ingested_at_utc TIMESTAMPTZ NOT NULL,
    magnitude DOUBLE PRECISION,
    depth_km DOUBLE PRECISION,
    latitude DOUBLE PRECISION NOT NULL,
    longitude DOUBLE PRECISION NOT NULL,
    place TEXT,
    source TEXT NOT NULL,
    is_synthetic BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE INDEX IF NOT EXISTS earthquake_events_live_origin_time_idx
    ON streaming.earthquake_events_live (origin_time_utc);

CREATE INDEX IF NOT EXISTS earthquake_events_live_synthetic_idx
    ON streaming.earthquake_events_live (is_synthetic);
