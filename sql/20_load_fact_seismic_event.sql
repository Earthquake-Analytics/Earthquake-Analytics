\set ON_ERROR_STOP on
BEGIN;

-- Refuse an empty or count-mismatched batch before modifying current facts.
SELECT set_config('earthquake.batch_id', :'batch_id', true);

DO $$
DECLARE
    requested_batch_id BIGINT :=
        current_setting('earthquake.batch_id')::BIGINT;
    staged_count BIGINT;
    expected_count BIGINT;
BEGIN
    SELECT count(*) INTO staged_count
    FROM earthquake_stage.stg_usgs_event
    WHERE batch_id = requested_batch_id;

    SELECT expected_row_count INTO expected_count
    FROM earthquake_dw.etl_batch_audit
    WHERE batch_id = requested_batch_id
      AND status = 'loading'
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Batch % is missing or is not in loading status', requested_batch_id;
    END IF;
    IF staged_count = 0 THEN
        RAISE EXCEPTION 'Batch % has no staged rows', requested_batch_id;
    END IF;
    IF expected_count IS NOT NULL AND staged_count <> expected_count THEN
        RAISE EXCEPTION
            'Batch % expected % rows but staging contains %',
            requested_batch_id, expected_count, staged_count;
    END IF;
END
$$;

-- Validate source values before writing revisions or current fact rows.
-- Numeric casts are compared with the unrestricted NUMERIC input so PostgreSQL
-- cannot silently round a value into the declared warehouse scale.
CREATE TEMP TABLE tmp_stage_preflight_errors (
    event_id TEXT,
    field_name TEXT NOT NULL,
    error_detail TEXT NOT NULL
) ON COMMIT DROP;

DO $$
DECLARE
    staged_row RECORD;
    field_value RECORD;
    source_numeric NUMERIC;
    typed_numeric NUMERIC;
    parsed_timestamp TIMESTAMPTZ;
    validation_error TEXT;
    invalid_count BIGINT;
BEGIN
    FOR staged_row IN
        SELECT *
        FROM earthquake_stage.stg_usgs_event
        WHERE batch_id = current_setting('earthquake.batch_id')::BIGINT
        ORDER BY stage_row_id
    LOOP
        IF NULLIF(btrim(staged_row.id), '') IS NULL THEN
            INSERT INTO tmp_stage_preflight_errors
            VALUES (staged_row.id, 'id', 'required event ID is blank');
        END IF;

        FOR field_value IN
            SELECT *
            FROM (VALUES
                ('latitude', staged_row.latitude, 'NUMERIC(14,12)', TRUE),
                ('longitude', staged_row.longitude, 'NUMERIC(14,11)', TRUE),
                ('depth', staged_row.depth, 'NUMERIC(15,12)', TRUE),
                ('mag', staged_row.mag, 'NUMERIC(14,13)', TRUE),
                ('nst', staged_row.nst, 'INTEGER', FALSE),
                ('gap', staged_row.gap, 'NUMERIC(15,12)', FALSE),
                ('dmin', staged_row.dmin, 'NUMERIC(16,14)', FALSE),
                ('rms', staged_row.rms, 'NUMERIC(14,13)', FALSE),
                ('horizontalError', staged_row.horizontalerror, 'NUMERIC(16,14)', FALSE),
                ('depthError', staged_row.deptherror, 'NUMERIC(16,14)', FALSE),
                ('magError', staged_row.magerror, 'NUMERIC(15,14)', FALSE),
                ('magNst', staged_row.magnst, 'INTEGER', FALSE)
            ) AS numeric_fields(field_name, raw_value, target_type, is_required)
        LOOP
            IF NULLIF(btrim(field_value.raw_value), '') IS NULL THEN
                IF field_value.is_required THEN
                    INSERT INTO tmp_stage_preflight_errors
                    VALUES (
                        staged_row.id,
                        field_value.field_name,
                        'required numeric value is blank'
                    );
                END IF;
                CONTINUE;
            END IF;

            IF btrim(field_value.raw_value) !~
                '^[+-]?([0-9]+([.][0-9]*)?|[.][0-9]+)([eE][+-]?[0-9]+)?$'
            THEN
                INSERT INTO tmp_stage_preflight_errors
                VALUES (
                    staged_row.id,
                    field_value.field_name,
                    'nonblank value is not a finite decimal number'
                );
                CONTINUE;
            END IF;

            BEGIN
                EXECUTE format(
                    'SELECT $1::NUMERIC, ($1::%s)::NUMERIC',
                    field_value.target_type
                )
                INTO source_numeric, typed_numeric
                USING btrim(field_value.raw_value);

                IF source_numeric <> typed_numeric THEN
                    INSERT INTO tmp_stage_preflight_errors
                    VALUES (
                        staged_row.id,
                        field_value.field_name,
                        format(
                            'value %s changes to %s at type %s',
                            field_value.raw_value,
                            typed_numeric,
                            field_value.target_type
                        )
                    );
                END IF;
                IF field_value.target_type = 'INTEGER' AND source_numeric < 0 THEN
                    INSERT INTO tmp_stage_preflight_errors
                    VALUES (
                        staged_row.id,
                        field_value.field_name,
                        'count-like value cannot be negative'
                    );
                END IF;
            EXCEPTION
                WHEN invalid_text_representation
                  OR numeric_value_out_of_range
                THEN
                    GET STACKED DIAGNOSTICS validation_error = MESSAGE_TEXT;
                    INSERT INTO tmp_stage_preflight_errors
                    VALUES (
                        staged_row.id,
                        field_value.field_name,
                        validation_error
                    );
            END;
        END LOOP;

        FOR field_value IN
            SELECT *
            FROM (VALUES
                ('time', staged_row.time, TRUE),
                ('updated', staged_row.updated, FALSE)
            ) AS timestamp_fields(field_name, raw_value, is_required)
        LOOP
            IF NULLIF(btrim(field_value.raw_value), '') IS NULL THEN
                IF field_value.is_required THEN
                    INSERT INTO tmp_stage_preflight_errors
                    VALUES (
                        staged_row.id,
                        field_value.field_name,
                        'required timestamp is blank'
                    );
                END IF;
                CONTINUE;
            END IF;

            IF btrim(field_value.raw_value) !~*
                '(Z|[+-][0-9]{2}:[0-9]{2})$'
            THEN
                INSERT INTO tmp_stage_preflight_errors
                VALUES (
                    staged_row.id,
                    field_value.field_name,
                    'timestamp must include an explicit UTC marker or offset'
                );
                CONTINUE;
            END IF;

            BEGIN
                EXECUTE 'SELECT $1::TIMESTAMPTZ'
                INTO parsed_timestamp
                USING btrim(field_value.raw_value);
            EXCEPTION
                WHEN invalid_text_representation
                  OR invalid_datetime_format
                  OR datetime_field_overflow
                THEN
                    GET STACKED DIAGNOSTICS validation_error = MESSAGE_TEXT;
                    INSERT INTO tmp_stage_preflight_errors
                    VALUES (
                        staged_row.id,
                        field_value.field_name,
                        validation_error
                    );
            END;
        END LOOP;

        FOR field_value IN
            SELECT *
            FROM (VALUES
                ('isShallow', staged_row.isshallow),
                ('isStrongEvent', staged_row.isstrongevent),
                ('isSignificantEvent', staged_row.issignificantevent)
            ) AS boolean_fields(field_name, raw_value)
        LOOP
            IF NULLIF(btrim(field_value.raw_value), '') IS NULL
               OR lower(btrim(field_value.raw_value)) NOT IN ('true', 'false')
            THEN
                INSERT INTO tmp_stage_preflight_errors
                VALUES (
                    staged_row.id,
                    field_value.field_name,
                    'boolean must be true or false'
                );
            END IF;
        END LOOP;

        FOR field_value IN
            SELECT *
            FROM (VALUES
                ('regionGroup', staged_row.regiongroup),
                ('MagnitudeBand', staged_row.magnitudeband),
                ('DepthBand', staged_row.depthband),
                ('QualityBand', staged_row.qualityband)
            ) AS required_fields(field_name, raw_value)
        LOOP
            IF NULLIF(btrim(field_value.raw_value), '') IS NULL THEN
                INSERT INTO tmp_stage_preflight_errors
                VALUES (
                    staged_row.id,
                    field_value.field_name,
                    'required derived value is blank'
                );
            END IF;
        END LOOP;
    END LOOP;

    SELECT count(*) INTO invalid_count FROM tmp_stage_preflight_errors;
    IF invalid_count > 0 THEN
        FOR field_value IN
            SELECT event_id, field_name, error_detail
            FROM tmp_stage_preflight_errors
            ORDER BY event_id, field_name
        LOOP
            RAISE NOTICE 'Invalid staging value: event_id=%, field=%, detail=%',
                field_value.event_id,
                field_value.field_name,
                field_value.error_detail;
        END LOOP;
        RAISE EXCEPTION
            'Batch preflight found % invalid or lossy source values; no event fact or revision rows were modified',
            invalid_count;
    END IF;
END
$$;

-- A transaction-level table lock makes the revision comparison and upsert
-- consistent if two loaders are accidentally started at the same time.
LOCK TABLE earthquake_dw.fact_seismic_event IN SHARE ROW EXCLUSIVE MODE;

CREATE TEMP TABLE tmp_event_load ON COMMIT DROP AS
SELECT
    s.stage_row_id,
    s.id AS usgs_event_id,
    s.time::TIMESTAMPTZ AS event_timestamp_utc,
    NULLIF(btrim(s.updated), '')::TIMESTAMPTZ AS updated_timestamp_utc,
    NULLIF(btrim(s.latitude), '')::NUMERIC(14, 12) AS latitude,
    NULLIF(btrim(s.longitude), '')::NUMERIC(14, 11) AS longitude,
    NULLIF(btrim(s.place), '') AS place,
    NULLIF(btrim(s.mag), '')::NUMERIC(14, 13) AS magnitude,
    NULLIF(btrim(s.depth), '')::NUMERIC(15, 12) AS depth_km,
    NULLIF(btrim(s.nst), '')::INTEGER AS nst,
    NULLIF(btrim(s.gap), '')::NUMERIC(15, 12) AS gap,
    NULLIF(btrim(s.dmin), '')::NUMERIC(16, 14) AS dmin,
    NULLIF(btrim(s.rms), '')::NUMERIC(14, 13) AS rms,
    NULLIF(btrim(s.horizontalerror), '')::NUMERIC(16, 14) AS horizontal_error,
    NULLIF(btrim(s.deptherror), '')::NUMERIC(16, 14) AS depth_error,
    NULLIF(btrim(s.magerror), '')::NUMERIC(15, 14) AS magnitude_error,
    NULLIF(btrim(s.magnst), '')::INTEGER AS magnitude_nst,
    NULLIF(btrim(s.magtype), '') AS magnitude_type_code,
    NULLIF(btrim(s.type), '') AS event_type,
    NULLIF(btrim(s.status), '') AS review_status,
    NULLIF(btrim(s.net), '') AS network_source_code,
    NULLIF(btrim(s.locationsource), '') AS location_source_code,
    NULLIF(btrim(s.magsource), '') AS magnitude_source_code,
    NULLIF(btrim(s.regiongroup), '') AS region_code,
    NULLIF(btrim(s.magnitudeband), '') AS magnitude_band_name,
    NULLIF(btrim(s.depthband), '') AS depth_band_name,
    lower(btrim(s.isshallow))::BOOLEAN AS is_shallow,
    lower(btrim(s.isstrongevent))::BOOLEAN AS is_strong_event,
    lower(btrim(s.issignificantevent))::BOOLEAN AS is_significant_event,
    NULLIF(btrim(s.qualityband), '') AS quality_band,
    md5((to_jsonb(s) - 'stage_row_id' - 'batch_id')::TEXT) AS source_row_hash,
    to_jsonb(s) - 'stage_row_id' - 'batch_id' AS source_payload
FROM earthquake_stage.stg_usgs_event AS s
WHERE s.batch_id = :batch_id;

-- Count new IDs and changed IDs before upsert, while the fact-table lock is held.
CREATE TEMP TABLE tmp_event_load_stats ON COMMIT DROP AS
SELECT
    count(*) FILTER (WHERE current_event.usgs_event_id IS NULL)::BIGINT
        AS inserted_event_count,
    count(*) FILTER (
        WHERE current_event.usgs_event_id IS NOT NULL
          AND current_event.source_row_hash <> incoming.source_row_hash
    )::BIGINT AS updated_event_count
FROM tmp_event_load AS incoming
LEFT JOIN earthquake_dw.fact_seismic_event AS current_event
  ON current_event.usgs_event_id = incoming.usgs_event_id;

-- Record a revision before replacing the current event row. Initial inserts
-- are not revisions and are counted in the batch audit instead.
INSERT INTO earthquake_dw.event_change_history (
    batch_id,
    usgs_event_id,
    change_type,
    old_row_hash,
    new_row_hash,
    old_payload,
    new_payload
)
SELECT
    :batch_id,
    incoming.usgs_event_id,
    'update',
    current_event.source_row_hash,
    incoming.source_row_hash,
    to_jsonb(current_event),
    incoming.source_payload
FROM tmp_event_load AS incoming
JOIN earthquake_dw.fact_seismic_event AS current_event
    ON current_event.usgs_event_id = incoming.usgs_event_id
WHERE current_event.source_row_hash <> incoming.source_row_hash;

-- Resolve source values first. The row-count assertion prevents inner joins
-- from silently dropping a staged event if a dimension member is missing.
CREATE TEMP TABLE tmp_resolved_event_load ON COMMIT DROP AS
WITH resolved AS (
    SELECT
        incoming.*,
        event_date.date_sk,
        updated_date.date_sk AS updated_date_sk,
        event_time.time_sk,
        region.region_sk,
        location.location_sk,
        magnitude_type.magnitude_type_sk,
        magnitude_band.magnitude_band_sk,
        depth_band.depth_band_sk,
        event_type.event_type_sk,
        network_source.catalog_source_sk AS network_source_sk,
        location_source.catalog_source_sk AS location_source_sk,
        magnitude_source.catalog_source_sk AS magnitude_source_sk
    FROM tmp_event_load AS incoming
    JOIN earthquake_dw.dim_date AS event_date
      ON event_date.date_value =
         (incoming.event_timestamp_utc AT TIME ZONE 'UTC')::DATE
    LEFT JOIN earthquake_dw.dim_date AS updated_date
      ON updated_date.date_value =
         (incoming.updated_timestamp_utc AT TIME ZONE 'UTC')::DATE
    JOIN earthquake_dw.dim_time AS event_time
      ON event_time.hour_of_day =
         EXTRACT(HOUR FROM incoming.event_timestamp_utc AT TIME ZONE 'UTC')::SMALLINT
    JOIN earthquake_dw.dim_region AS region
      ON region.region_scheme = 'phase2_region_group_v1'
     AND region.region_code = incoming.region_code
    LEFT JOIN earthquake_dw.dim_location AS location
      ON location.location_business_key =
         jsonb_build_array(
             incoming.latitude,
             incoming.longitude,
             incoming.place
         )::TEXT
    LEFT JOIN earthquake_dw.dim_magnitude_type AS magnitude_type
      ON magnitude_type.magnitude_type_code = incoming.magnitude_type_code
    JOIN earthquake_dw.dim_magnitude_band AS magnitude_band
      ON magnitude_band.band_name = incoming.magnitude_band_name
     AND magnitude_band.definition_version = 'phase2_v1'
    JOIN earthquake_dw.dim_depth_band AS depth_band
      ON depth_band.band_name = incoming.depth_band_name
     AND depth_band.definition_version = 'phase2_v1'
    LEFT JOIN earthquake_dw.dim_event_type AS event_type
      ON event_type.event_type_business_key =
         jsonb_build_array(incoming.event_type, incoming.review_status)::TEXT
    LEFT JOIN earthquake_dw.dim_catalog_source AS network_source
      ON network_source.source_code = incoming.network_source_code
    LEFT JOIN earthquake_dw.dim_catalog_source AS location_source
      ON location_source.source_code = incoming.location_source_code
    LEFT JOIN earthquake_dw.dim_catalog_source AS magnitude_source
      ON magnitude_source.source_code = incoming.magnitude_source_code
)
SELECT * FROM resolved;

DO $$
DECLARE
    requested_batch_id BIGINT :=
        current_setting('earthquake.batch_id')::BIGINT;
    staged_count BIGINT;
    resolved_count BIGINT;
BEGIN
    SELECT count(*) INTO staged_count
    FROM tmp_event_load;
    SELECT count(*) INTO resolved_count
    FROM tmp_resolved_event_load;

    IF staged_count <> resolved_count THEN
        RAISE EXCEPTION
            'Batch % resolved % of % staged events; check date, time, region, and band dimensions',
            requested_batch_id, resolved_count, staged_count;
    END IF;
END
$$;

INSERT INTO earthquake_dw.fact_seismic_event (
    usgs_event_id,
    event_timestamp_utc,
    updated_timestamp_utc,
    date_sk,
    updated_date_sk,
    time_sk,
    region_sk,
    location_sk,
    magnitude_type_sk,
    magnitude_band_sk,
    depth_band_sk,
    event_type_sk,
    network_source_sk,
    location_source_sk,
    magnitude_source_sk,
    magnitude,
    depth_km,
    nst,
    gap,
    dmin,
    rms,
    horizontal_error,
    depth_error,
    magnitude_error,
    magnitude_nst,
    is_shallow,
    is_strong_event,
    is_significant_event,
    quality_band,
    source_row_hash,
    source_batch_id
)
SELECT
    usgs_event_id,
    event_timestamp_utc,
    updated_timestamp_utc,
    date_sk,
    updated_date_sk,
    time_sk,
    region_sk,
    location_sk,
    magnitude_type_sk,
    magnitude_band_sk,
    depth_band_sk,
    event_type_sk,
    network_source_sk,
    location_source_sk,
    magnitude_source_sk,
    magnitude,
    depth_km,
    nst,
    gap,
    dmin,
    rms,
    horizontal_error,
    depth_error,
    magnitude_error,
    magnitude_nst,
    is_shallow,
    is_strong_event,
    is_significant_event,
    quality_band,
    source_row_hash,
    :batch_id
FROM tmp_resolved_event_load
ON CONFLICT (usgs_event_id) DO UPDATE SET
    event_timestamp_utc = EXCLUDED.event_timestamp_utc,
    updated_timestamp_utc = EXCLUDED.updated_timestamp_utc,
    date_sk = EXCLUDED.date_sk,
    updated_date_sk = EXCLUDED.updated_date_sk,
    time_sk = EXCLUDED.time_sk,
    region_sk = EXCLUDED.region_sk,
    location_sk = EXCLUDED.location_sk,
    magnitude_type_sk = EXCLUDED.magnitude_type_sk,
    magnitude_band_sk = EXCLUDED.magnitude_band_sk,
    depth_band_sk = EXCLUDED.depth_band_sk,
    event_type_sk = EXCLUDED.event_type_sk,
    network_source_sk = EXCLUDED.network_source_sk,
    location_source_sk = EXCLUDED.location_source_sk,
    magnitude_source_sk = EXCLUDED.magnitude_source_sk,
    magnitude = EXCLUDED.magnitude,
    depth_km = EXCLUDED.depth_km,
    nst = EXCLUDED.nst,
    gap = EXCLUDED.gap,
    dmin = EXCLUDED.dmin,
    rms = EXCLUDED.rms,
    horizontal_error = EXCLUDED.horizontal_error,
    depth_error = EXCLUDED.depth_error,
    magnitude_error = EXCLUDED.magnitude_error,
    magnitude_nst = EXCLUDED.magnitude_nst,
    is_shallow = EXCLUDED.is_shallow,
    is_strong_event = EXCLUDED.is_strong_event,
    is_significant_event = EXCLUDED.is_significant_event,
    quality_band = EXCLUDED.quality_band,
    source_row_hash = EXCLUDED.source_row_hash,
    source_batch_id = EXCLUDED.source_batch_id,
    loaded_at = now()
WHERE earthquake_dw.fact_seismic_event.source_row_hash
      <> EXCLUDED.source_row_hash;

-- Counts compare this batch to the current fact after the upsert.
UPDATE earthquake_dw.etl_batch_audit AS audit
SET
    staged_row_count = (
        SELECT count(*)
        FROM earthquake_stage.stg_usgs_event AS staged
        WHERE staged.batch_id = :batch_id
    ),
    inserted_event_count = coalesce(audit.inserted_event_count, stats.inserted_event_count),
    updated_event_count = coalesce(audit.updated_event_count, stats.updated_event_count)
FROM tmp_event_load_stats AS stats
WHERE audit.batch_id = :batch_id;

-- Refresh aggregates and mark the batch successful inside this transaction.
SELECT set_config('earthquake.atomic_load', 'true', true);
\ir 21_refresh_fact_region_daily_seismicity.sql

COMMIT;
