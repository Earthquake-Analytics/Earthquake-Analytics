-- One audit row records each input file/snapshot load.
CREATE TABLE IF NOT EXISTS earthquake_dw.etl_batch_audit (
    batch_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_file TEXT NOT NULL,
    source_sha256 TEXT NOT NULL,
    extraction_timestamp_utc TIMESTAMPTZ NOT NULL,
    source_url TEXT NOT NULL,
    source_filters JSONB NOT NULL,
    expected_row_count BIGINT,
    staged_row_count BIGINT,
    inserted_event_count BIGINT,
    updated_event_count BIGINT,
    status TEXT NOT NULL DEFAULT 'loading',
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at TIMESTAMPTZ,
    error_message TEXT,
    CONSTRAINT etl_batch_audit_sha256_format
        CHECK (source_sha256 ~ '^[0-9a-fA-F]{64}$'),
    CONSTRAINT etl_batch_audit_expected_count_nonnegative
        CHECK (expected_row_count IS NULL OR expected_row_count >= 0),
    CONSTRAINT etl_batch_audit_staged_count_nonnegative
        CHECK (staged_row_count IS NULL OR staged_row_count >= 0),
    CONSTRAINT etl_batch_audit_inserted_count_nonnegative
        CHECK (inserted_event_count IS NULL OR inserted_event_count >= 0),
    CONSTRAINT etl_batch_audit_updated_count_nonnegative
        CHECK (updated_event_count IS NULL OR updated_event_count >= 0),
    CONSTRAINT etl_batch_audit_status_valid
        CHECK (status IN ('loading', 'succeeded', 'failed', 'succeeded_with_rejections'))
);

-- This table records revisions separately from the one-current-row event fact.
CREATE TABLE IF NOT EXISTS earthquake_dw.event_change_history (
    change_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    batch_id BIGINT NOT NULL,
    usgs_event_id TEXT NOT NULL,
    change_type TEXT NOT NULL DEFAULT 'update',
    changed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    old_row_hash TEXT NOT NULL,
    new_row_hash TEXT NOT NULL,
    old_payload JSONB NOT NULL,
    new_payload JSONB NOT NULL,
    CONSTRAINT event_change_history_batch_fk
        FOREIGN KEY (batch_id)
        REFERENCES earthquake_dw.etl_batch_audit (batch_id)
        ON DELETE RESTRICT,
    CONSTRAINT event_change_history_type_valid
        CHECK (change_type IN ('update')),
    CONSTRAINT event_change_history_hashes_differ
        CHECK (old_row_hash <> new_row_hash),
    CONSTRAINT event_change_history_batch_event_unique
        UNIQUE (batch_id, usgs_event_id)
);

CREATE INDEX IF NOT EXISTS event_change_history_event_time_idx
    ON earthquake_dw.event_change_history (usgs_event_id, changed_at DESC);

CREATE INDEX IF NOT EXISTS event_change_history_batch_idx
    ON earthquake_dw.event_change_history (batch_id);
