\set ON_ERROR_STOP on

DO $$
DECLARE
    current_batch_status TEXT;
    event_rows BIGINT;
    distinct_event_ids BIGINT;
    daily_event_total BIGINT;
    daily_groups BIGINT;
    event_date_min DATE;
    event_date_max DATE;
    min_magnitude NUMERIC;
    max_magnitude NUMERIC;
    year_2024 BIGINT;
    year_2025 BIGINT;
    daily_group_mismatches BIGINT;
    unresolved_dimensions BIGINT;
BEGIN
    IF current_database() <> 'earthquake_analytics_test' THEN
        RAISE EXCEPTION
            'OLAP validation is restricted to earthquake_analytics_test; current database is %',
            current_database();
    END IF;

    SELECT status INTO current_batch_status
    FROM earthquake_dw.etl_batch_audit
    ORDER BY batch_id DESC
    LIMIT 1;

    IF current_batch_status IS DISTINCT FROM 'succeeded' THEN
        RAISE EXCEPTION
            'Latest warehouse batch is not succeeded (status: %)',
            current_batch_status;
    END IF;

    SELECT count(*), count(DISTINCT usgs_event_id),
           min((event_timestamp_utc AT TIME ZONE 'UTC')::DATE),
           max((event_timestamp_utc AT TIME ZONE 'UTC')::DATE),
           min(magnitude), max(magnitude)
    INTO event_rows, distinct_event_ids, event_date_min, event_date_max,
         min_magnitude, max_magnitude
    FROM earthquake_dw.fact_seismic_event;

    IF event_rows <> 14957 OR distinct_event_ids <> 14957 THEN
        RAISE EXCEPTION
            'Event fact count/uniqueness mismatch: rows %, distinct IDs %',
            event_rows, distinct_event_ids;
    END IF;
    IF event_date_min <> DATE '2024-01-01'
       OR event_date_max <> DATE '2025-12-31'
       OR min_magnitude <> 4.5
       OR max_magnitude <> 8.8
    THEN
        RAISE EXCEPTION
            'Event range mismatch: dates %..%, magnitude %..%',
            event_date_min, event_date_max, min_magnitude, max_magnitude;
    END IF;

    SELECT
        count(*) FILTER (WHERE date_dimension.calendar_year = 2024),
        count(*) FILTER (WHERE date_dimension.calendar_year = 2025)
    INTO year_2024, year_2025
    FROM earthquake_dw.fact_seismic_event AS event
    JOIN earthquake_dw.dim_date AS date_dimension
      ON date_dimension.date_sk = event.date_sk;

    IF year_2024 <> 6397 OR year_2025 <> 8560 THEN
        RAISE EXCEPTION
            'Year reference mismatch: 2024 %, 2025 %',
            year_2024, year_2025;
    END IF;

    SELECT count(*), coalesce(sum(event_count), 0)
    INTO daily_groups, daily_event_total
    FROM earthquake_dw.fact_region_daily_seismicity;

    IF daily_groups <> 1709 THEN
        RAISE EXCEPTION
            'Initial-snapshot daily group count mismatch: expected 1709, found %',
            daily_groups;
    END IF;
    IF daily_event_total <> event_rows THEN
        RAISE EXCEPTION
            'Daily event total % does not match event fact count %',
            daily_event_total, event_rows;
    END IF;

    WITH derived_daily AS (
        SELECT region_sk, date_sk, count(*)::BIGINT AS event_count,
               count(*) FILTER (WHERE is_strong_event)::BIGINT AS strong_event_count,
               count(*) FILTER (WHERE is_significant_event)::BIGINT AS significant_event_count,
               count(*) FILTER (WHERE is_shallow)::BIGINT AS shallow_event_count,
               sum(magnitude) AS magnitude_sum,
               count(magnitude)::BIGINT AS magnitude_valid_count,
               sum(depth_km) AS depth_sum_km,
               count(depth_km)::BIGINT AS depth_valid_count,
               min(magnitude) AS minimum_magnitude,
               max(magnitude) AS maximum_magnitude
        FROM earthquake_dw.fact_seismic_event
        GROUP BY region_sk, date_sk
    ),
    mismatches AS (
        SELECT
            derived.region_sk AS derived_region_sk,
            stored.region_sk AS stored_region_sk,
            derived.date_sk AS derived_date_sk,
            stored.date_sk AS stored_date_sk,
            derived.event_count AS derived_event_count,
            stored.event_count AS stored_event_count,
            derived.strong_event_count AS derived_strong_event_count,
            stored.strong_event_count AS stored_strong_event_count,
            derived.significant_event_count AS derived_significant_event_count,
            stored.significant_event_count AS stored_significant_event_count,
            derived.shallow_event_count AS derived_shallow_event_count,
            stored.shallow_event_count AS stored_shallow_event_count,
            derived.magnitude_sum AS derived_magnitude_sum,
            stored.magnitude_sum AS stored_magnitude_sum,
            derived.magnitude_valid_count AS derived_magnitude_valid_count,
            stored.magnitude_valid_count AS stored_magnitude_valid_count,
            derived.depth_sum_km AS derived_depth_sum_km,
            stored.depth_sum_km AS stored_depth_sum_km,
            derived.depth_valid_count AS derived_depth_valid_count,
            stored.depth_valid_count AS stored_depth_valid_count,
            derived.minimum_magnitude AS derived_minimum_magnitude,
            stored.minimum_magnitude AS stored_minimum_magnitude,
            derived.maximum_magnitude AS derived_maximum_magnitude,
            stored.maximum_magnitude AS stored_maximum_magnitude
        FROM derived_daily AS derived
        FULL OUTER JOIN earthquake_dw.fact_region_daily_seismicity AS stored
          ON stored.region_sk = derived.region_sk
         AND stored.date_sk = derived.date_sk
    )
    SELECT count(*) INTO daily_group_mismatches
    FROM mismatches
    WHERE derived_region_sk IS NULL OR stored_region_sk IS NULL
       OR derived_event_count IS DISTINCT FROM stored_event_count
       OR derived_strong_event_count IS DISTINCT FROM stored_strong_event_count
       OR derived_significant_event_count IS DISTINCT FROM stored_significant_event_count
       OR derived_shallow_event_count IS DISTINCT FROM stored_shallow_event_count
       OR derived_magnitude_sum IS DISTINCT FROM stored_magnitude_sum
       OR derived_magnitude_valid_count IS DISTINCT FROM stored_magnitude_valid_count
       OR derived_depth_sum_km IS DISTINCT FROM stored_depth_sum_km
       OR derived_depth_valid_count IS DISTINCT FROM stored_depth_valid_count
       OR derived_minimum_magnitude IS DISTINCT FROM stored_minimum_magnitude
       OR derived_maximum_magnitude IS DISTINCT FROM stored_maximum_magnitude;

    IF daily_group_mismatches <> 0 THEN
        RAISE EXCEPTION
            'Found % Region × UTC Date aggregate mismatches',
            daily_group_mismatches;
    END IF;

    SELECT count(*) INTO unresolved_dimensions
    FROM earthquake_dw.fact_seismic_event AS event
    LEFT JOIN earthquake_dw.dim_date AS event_date
      ON event_date.date_sk = event.date_sk
    LEFT JOIN earthquake_dw.dim_time AS event_time
      ON event_time.time_sk = event.time_sk
    LEFT JOIN earthquake_dw.dim_region AS region
      ON region.region_sk = event.region_sk
    LEFT JOIN earthquake_dw.dim_magnitude_band AS magnitude_band
      ON magnitude_band.magnitude_band_sk = event.magnitude_band_sk
    LEFT JOIN earthquake_dw.dim_depth_band AS depth_band
      ON depth_band.depth_band_sk = event.depth_band_sk
    WHERE event_date.date_sk IS NULL OR event_time.time_sk IS NULL
       OR region.region_sk IS NULL OR magnitude_band.magnitude_band_sk IS NULL
       OR depth_band.depth_band_sk IS NULL;

    IF unresolved_dimensions <> 0 THEN
        RAISE EXCEPTION
            'Found % event fact rows with unresolved required dimension keys',
            unresolved_dimensions;
    END IF;

    RAISE NOTICE
        'PASS: batch %, events %, unique IDs %, UTC dates %..%, magnitude %..%, year counts 2024=% / 2025=%, daily groups %, daily event total %, daily mismatches %, unresolved dimensions %',
        1, event_rows, distinct_event_ids, event_date_min, event_date_max,
        min_magnitude, max_magnitude, year_2024, year_2025, daily_groups,
        daily_event_total, daily_group_mismatches, unresolved_dimensions;
END
$$;
