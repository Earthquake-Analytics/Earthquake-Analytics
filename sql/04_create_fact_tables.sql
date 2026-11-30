-- Current-state event fact: one row per USGS event ID.
CREATE TABLE IF NOT EXISTS earthquake_dw.fact_seismic_event (
    event_sk BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    usgs_event_id TEXT NOT NULL,
    event_timestamp_utc TIMESTAMPTZ NOT NULL,
    updated_timestamp_utc TIMESTAMPTZ,
    date_sk BIGINT NOT NULL,
    updated_date_sk BIGINT,
    time_sk BIGINT NOT NULL,
    region_sk BIGINT NOT NULL,
    location_sk BIGINT,
    magnitude_type_sk BIGINT,
    magnitude_band_sk BIGINT NOT NULL,
    depth_band_sk BIGINT NOT NULL,
    event_type_sk BIGINT,
    network_source_sk BIGINT,
    location_source_sk BIGINT,
    magnitude_source_sk BIGINT,
    magnitude NUMERIC(14, 13) NOT NULL,
    depth_km NUMERIC(15, 12) NOT NULL,
    event_count SMALLINT NOT NULL DEFAULT 1,
    nst INTEGER,
    gap NUMERIC(15, 12),
    dmin NUMERIC(16, 14),
    rms NUMERIC(14, 13),
    horizontal_error NUMERIC(16, 14),
    depth_error NUMERIC(16, 14),
    magnitude_error NUMERIC(15, 14),
    magnitude_nst INTEGER,
    is_shallow BOOLEAN NOT NULL,
    is_strong_event BOOLEAN NOT NULL,
    is_significant_event BOOLEAN NOT NULL,
    quality_band TEXT NOT NULL,
    source_row_hash TEXT NOT NULL,
    source_batch_id BIGINT NOT NULL,
    loaded_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT fact_seismic_event_usgs_id_unique UNIQUE (usgs_event_id),
    CONSTRAINT fact_seismic_event_source_batch_fk
        FOREIGN KEY (source_batch_id)
        REFERENCES earthquake_dw.etl_batch_audit (batch_id)
        ON DELETE RESTRICT,
    CONSTRAINT fact_seismic_event_quality_band_valid
        CHECK (quality_band IN ('Good', 'Incomplete', 'Review')),
    CONSTRAINT fact_seismic_event_hash_format
        CHECK (source_row_hash ~ '^[0-9a-f]{32}$'),
    CONSTRAINT fact_seismic_event_shallow_rule
        CHECK (is_shallow = (depth_km < 70)),
    CONSTRAINT fact_seismic_event_strong_rule
        CHECK (is_strong_event = (magnitude >= 6)),
    CONSTRAINT fact_seismic_event_significant_rule
        CHECK (is_significant_event = (magnitude >= 7)),
    CONSTRAINT fact_seismic_event_magnitude_range
        CHECK (magnitude >= 4.5),
    CONSTRAINT fact_seismic_event_nst_nonnegative
        CHECK (nst IS NULL OR nst >= 0),
    CONSTRAINT fact_seismic_event_magnitude_nst_nonnegative
        CHECK (magnitude_nst IS NULL OR magnitude_nst >= 0),
    CONSTRAINT fact_seismic_event_depth_range
        CHECK (depth_km BETWEEN 0 AND 700),
    CONSTRAINT fact_seismic_event_count_is_one
        CHECK (event_count = 1)
);

-- Sparse aggregate fact: one row per observed Region × UTC Date.
CREATE TABLE IF NOT EXISTS earthquake_dw.fact_region_daily_seismicity (
    region_daily_sk BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    region_sk BIGINT NOT NULL,
    date_sk BIGINT NOT NULL,
    event_count BIGINT NOT NULL,
    strong_event_count BIGINT NOT NULL,
    significant_event_count BIGINT NOT NULL,
    shallow_event_count BIGINT NOT NULL,
    magnitude_sum NUMERIC(30, 13) NOT NULL,
    magnitude_valid_count BIGINT NOT NULL,
    depth_sum_km NUMERIC(30, 12) NOT NULL,
    depth_valid_count BIGINT NOT NULL,
    minimum_magnitude NUMERIC(14, 13) NOT NULL,
    maximum_magnitude NUMERIC(14, 13) NOT NULL,
    refreshed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT fact_region_daily_region_date_unique UNIQUE (region_sk, date_sk),
    CONSTRAINT fact_region_daily_event_count_positive CHECK (event_count > 0),
    CONSTRAINT fact_region_daily_counts_nonnegative CHECK (
        strong_event_count >= 0
        AND significant_event_count >= 0
        AND shallow_event_count >= 0
        AND magnitude_valid_count >= 0
        AND depth_valid_count >= 0
    ),
    CONSTRAINT fact_region_daily_counts_bounded CHECK (
        strong_event_count <= event_count
        AND significant_event_count <= event_count
        AND significant_event_count <= strong_event_count
        AND shallow_event_count <= event_count
    ),
    CONSTRAINT fact_region_daily_magnitude_order CHECK (
        minimum_magnitude <= maximum_magnitude
    )
);
