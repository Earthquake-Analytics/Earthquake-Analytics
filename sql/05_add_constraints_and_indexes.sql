-- Add referential integrity after both dimensions and facts exist.
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'fact_seismic_event_date_fk'
          AND conrelid = 'earthquake_dw.fact_seismic_event'::regclass
    ) THEN
        ALTER TABLE earthquake_dw.fact_seismic_event
            ADD CONSTRAINT fact_seismic_event_date_fk
            FOREIGN KEY (date_sk) REFERENCES earthquake_dw.dim_date (date_sk)
            ON DELETE RESTRICT;
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'fact_seismic_event_updated_date_fk'
          AND conrelid = 'earthquake_dw.fact_seismic_event'::regclass
    ) THEN
        ALTER TABLE earthquake_dw.fact_seismic_event
            ADD CONSTRAINT fact_seismic_event_updated_date_fk
            FOREIGN KEY (updated_date_sk) REFERENCES earthquake_dw.dim_date (date_sk)
            ON DELETE RESTRICT;
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'fact_seismic_event_time_fk'
          AND conrelid = 'earthquake_dw.fact_seismic_event'::regclass
    ) THEN
        ALTER TABLE earthquake_dw.fact_seismic_event
            ADD CONSTRAINT fact_seismic_event_time_fk
            FOREIGN KEY (time_sk) REFERENCES earthquake_dw.dim_time (time_sk)
            ON DELETE RESTRICT;
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'fact_seismic_event_region_fk'
          AND conrelid = 'earthquake_dw.fact_seismic_event'::regclass
    ) THEN
        ALTER TABLE earthquake_dw.fact_seismic_event
            ADD CONSTRAINT fact_seismic_event_region_fk
            FOREIGN KEY (region_sk) REFERENCES earthquake_dw.dim_region (region_sk)
            ON DELETE RESTRICT;
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'fact_seismic_event_location_fk'
          AND conrelid = 'earthquake_dw.fact_seismic_event'::regclass
    ) THEN
        ALTER TABLE earthquake_dw.fact_seismic_event
            ADD CONSTRAINT fact_seismic_event_location_fk
            FOREIGN KEY (location_sk) REFERENCES earthquake_dw.dim_location (location_sk)
            ON DELETE RESTRICT;
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'fact_seismic_event_magnitude_type_fk'
          AND conrelid = 'earthquake_dw.fact_seismic_event'::regclass
    ) THEN
        ALTER TABLE earthquake_dw.fact_seismic_event
            ADD CONSTRAINT fact_seismic_event_magnitude_type_fk
            FOREIGN KEY (magnitude_type_sk)
            REFERENCES earthquake_dw.dim_magnitude_type (magnitude_type_sk)
            ON DELETE RESTRICT;
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'fact_seismic_event_magnitude_band_fk'
          AND conrelid = 'earthquake_dw.fact_seismic_event'::regclass
    ) THEN
        ALTER TABLE earthquake_dw.fact_seismic_event
            ADD CONSTRAINT fact_seismic_event_magnitude_band_fk
            FOREIGN KEY (magnitude_band_sk)
            REFERENCES earthquake_dw.dim_magnitude_band (magnitude_band_sk)
            ON DELETE RESTRICT;
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'fact_seismic_event_depth_band_fk'
          AND conrelid = 'earthquake_dw.fact_seismic_event'::regclass
    ) THEN
        ALTER TABLE earthquake_dw.fact_seismic_event
            ADD CONSTRAINT fact_seismic_event_depth_band_fk
            FOREIGN KEY (depth_band_sk)
            REFERENCES earthquake_dw.dim_depth_band (depth_band_sk)
            ON DELETE RESTRICT;
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'fact_seismic_event_event_type_fk'
          AND conrelid = 'earthquake_dw.fact_seismic_event'::regclass
    ) THEN
        ALTER TABLE earthquake_dw.fact_seismic_event
            ADD CONSTRAINT fact_seismic_event_event_type_fk
            FOREIGN KEY (event_type_sk) REFERENCES earthquake_dw.dim_event_type (event_type_sk)
            ON DELETE RESTRICT;
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'fact_seismic_event_network_source_fk'
          AND conrelid = 'earthquake_dw.fact_seismic_event'::regclass
    ) THEN
        ALTER TABLE earthquake_dw.fact_seismic_event
            ADD CONSTRAINT fact_seismic_event_network_source_fk
            FOREIGN KEY (network_source_sk)
            REFERENCES earthquake_dw.dim_catalog_source (catalog_source_sk)
            ON DELETE RESTRICT;
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'fact_seismic_event_location_source_fk'
          AND conrelid = 'earthquake_dw.fact_seismic_event'::regclass
    ) THEN
        ALTER TABLE earthquake_dw.fact_seismic_event
            ADD CONSTRAINT fact_seismic_event_location_source_fk
            FOREIGN KEY (location_source_sk)
            REFERENCES earthquake_dw.dim_catalog_source (catalog_source_sk)
            ON DELETE RESTRICT;
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'fact_seismic_event_magnitude_source_fk'
          AND conrelid = 'earthquake_dw.fact_seismic_event'::regclass
    ) THEN
        ALTER TABLE earthquake_dw.fact_seismic_event
            ADD CONSTRAINT fact_seismic_event_magnitude_source_fk
            FOREIGN KEY (magnitude_source_sk)
            REFERENCES earthquake_dw.dim_catalog_source (catalog_source_sk)
            ON DELETE RESTRICT;
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'fact_region_daily_region_fk'
          AND conrelid = 'earthquake_dw.fact_region_daily_seismicity'::regclass
    ) THEN
        ALTER TABLE earthquake_dw.fact_region_daily_seismicity
            ADD CONSTRAINT fact_region_daily_region_fk
            FOREIGN KEY (region_sk) REFERENCES earthquake_dw.dim_region (region_sk)
            ON DELETE RESTRICT;
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'fact_region_daily_date_fk'
          AND conrelid = 'earthquake_dw.fact_region_daily_seismicity'::regclass
    ) THEN
        ALTER TABLE earthquake_dw.fact_region_daily_seismicity
            ADD CONSTRAINT fact_region_daily_date_fk
            FOREIGN KEY (date_sk) REFERENCES earthquake_dw.dim_date (date_sk)
            ON DELETE RESTRICT;
    END IF;
END
$$;

-- Useful access paths for common report filters and joins.
CREATE INDEX IF NOT EXISTS fact_seismic_event_event_time_idx
    ON earthquake_dw.fact_seismic_event (event_timestamp_utc);
CREATE INDEX IF NOT EXISTS fact_seismic_event_date_region_idx
    ON earthquake_dw.fact_seismic_event (date_sk, region_sk);
CREATE INDEX IF NOT EXISTS fact_seismic_event_magnitude_idx
    ON earthquake_dw.fact_seismic_event (magnitude);
CREATE INDEX IF NOT EXISTS fact_seismic_event_region_idx
    ON earthquake_dw.fact_seismic_event (region_sk);
CREATE INDEX IF NOT EXISTS fact_seismic_event_magnitude_band_idx
    ON earthquake_dw.fact_seismic_event (magnitude_band_sk);
CREATE INDEX IF NOT EXISTS fact_seismic_event_depth_band_idx
    ON earthquake_dw.fact_seismic_event (depth_band_sk);
CREATE INDEX IF NOT EXISTS fact_seismic_event_event_type_idx
    ON earthquake_dw.fact_seismic_event (event_type_sk);
CREATE INDEX IF NOT EXISTS fact_seismic_event_magnitude_type_idx
    ON earthquake_dw.fact_seismic_event (magnitude_type_sk);
CREATE INDEX IF NOT EXISTS fact_seismic_event_source_batch_idx
    ON earthquake_dw.fact_seismic_event (source_batch_id);
CREATE INDEX IF NOT EXISTS fact_region_daily_date_region_idx
    ON earthquake_dw.fact_region_daily_seismicity (date_sk, region_sk);
CREATE INDEX IF NOT EXISTS dim_location_coordinates_idx
    ON earthquake_dw.dim_location (latitude, longitude);
