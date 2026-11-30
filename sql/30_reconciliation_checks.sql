\set ON_ERROR_STOP on

-- These are actual query results, not hard-coded expected totals. The Phase 2
-- report contains reference counts for the original snapshot; later USGS
-- revisions can legitimately change those values.

-- Audit state and source/staging count agreement for this batch.
SELECT
    audit.batch_id,
    audit.source_file,
    audit.source_sha256,
    audit.expected_row_count,
    audit.staged_row_count,
    audit.inserted_event_count,
    audit.updated_event_count,
    audit.status,
    CASE
        WHEN audit.status = 'succeeded'
         AND audit.staged_row_count = audit.expected_row_count
            THEN 'PASS'
        ELSE 'FAIL'
    END AS reconciliation_status,
    CASE
        WHEN audit.status <> 'succeeded'
            THEN 'Batch did not finish successfully.'
        WHEN audit.staged_row_count IS DISTINCT FROM audit.expected_row_count
            THEN 'Staged row count differs from the recorded source expectation.'
        ELSE 'Batch status and recorded row count agree.'
    END AS explanation
FROM earthquake_dw.etl_batch_audit AS audit
WHERE audit.batch_id = :batch_id;

-- Missing staged IDs always indicate an incomplete current event fact.
WITH missing_ids AS (
    SELECT staged.id
    FROM earthquake_stage.stg_usgs_event AS staged
    WHERE staged.batch_id = :batch_id
      AND NOT EXISTS (
          SELECT 1
          FROM earthquake_dw.fact_seismic_event AS event
          WHERE event.usgs_event_id = staged.id
      )
)
SELECT
    count(*) AS staged_event_ids_missing_from_fact,
    CASE WHEN count(*) = 0 THEN 'PASS' ELSE 'FAIL' END AS reconciliation_status,
    CASE
        WHEN count(*) = 0 THEN 'Every staged event ID has a current fact row.'
        ELSE 'One or more staged source event IDs are absent from the current event fact.'
    END AS explanation,
    (SELECT array_agg(sample.id ORDER BY sample.id)
     FROM (
         SELECT id
         FROM missing_ids
         ORDER BY id
         LIMIT 25
     ) AS sample) AS sample_event_ids
FROM missing_ids;

-- Detail rows identify every missing ID; normally this query returns none.
SELECT
    staged.id AS missing_event_id,
    'FAIL: staged source event ID is absent from the current event fact'
        AS reconciliation_status
FROM earthquake_stage.stg_usgs_event AS staged
WHERE staged.batch_id = :batch_id
  AND NOT EXISTS (
      SELECT 1
      FROM earthquake_dw.fact_seismic_event AS event
      WHERE event.usgs_event_id = staged.id
  )
ORDER BY staged.id;

-- Absence from a later snapshot is not a deletion instruction. It is a failure
-- only for the initial successful load; later cases are reported for review.
WITH prior_success AS (
    SELECT EXISTS (
        SELECT 1
        FROM earthquake_dw.etl_batch_audit AS prior
        WHERE prior.status = 'succeeded'
          AND prior.batch_id <> :batch_id
    ) AS has_prior_success
),
extra_events AS (
    SELECT event.usgs_event_id
    FROM earthquake_dw.fact_seismic_event AS event
    WHERE NOT EXISTS (
        SELECT 1
        FROM earthquake_stage.stg_usgs_event AS staged
        WHERE staged.batch_id = :batch_id
          AND staged.id = event.usgs_event_id
    )
)
SELECT
    count(*) AS warehouse_event_ids_absent_from_this_batch,
    (SELECT has_prior_success FROM prior_success) AS prior_successful_batch_exists,
    CASE
        WHEN count(*) = 0 THEN 'PASS'
        WHEN (SELECT has_prior_success FROM prior_success) THEN 'INFO'
        ELSE 'FAIL'
    END AS reconciliation_status,
    CASE
        WHEN count(*) = 0
            THEN 'Every current warehouse event is present in this batch.'
        WHEN (SELECT has_prior_success FROM prior_success)
            THEN 'Retained warehouse events absent from this snapshot; do not delete without approved tombstone rules.'
        ELSE 'Initial load contains warehouse events absent from its source batch.'
    END AS explanation,
    (SELECT array_agg(sample.usgs_event_id ORDER BY sample.usgs_event_id)
     FROM (
         SELECT usgs_event_id
         FROM extra_events
         ORDER BY usgs_event_id
         LIMIT 25
     ) AS sample) AS sample_event_ids
FROM extra_events;

-- List all warehouse IDs absent from this batch for follow-up. Later snapshots
-- report these as retained events because absence is not a deletion signal.
WITH prior_success AS (
    SELECT EXISTS (
        SELECT 1
        FROM earthquake_dw.etl_batch_audit AS prior
        WHERE prior.status = 'succeeded'
          AND prior.batch_id <> :batch_id
    ) AS has_prior_success
)
SELECT
    event.usgs_event_id AS warehouse_event_id_absent_from_batch,
    CASE
        WHEN (SELECT has_prior_success FROM prior_success)
            THEN 'INFO: retained warehouse event absent from this snapshot'
        ELSE 'FAIL: initial load has a warehouse event absent from its source batch'
    END AS reconciliation_status
FROM earthquake_dw.fact_seismic_event AS event
WHERE NOT EXISTS (
    SELECT 1
    FROM earthquake_stage.stg_usgs_event AS staged
    WHERE staged.batch_id = :batch_id
      AND staged.id = event.usgs_event_id
)
ORDER BY event.usgs_event_id;

-- Compare event timestamp and magnitude ranges directly for the staged IDs.
-- The separate ID checks above identify missing or retained extra events.
WITH source_values AS (
    SELECT
        count(*) AS source_rows,
        min(staged.time::TIMESTAMPTZ) AS minimum_event_timestamp_utc,
        max(staged.time::TIMESTAMPTZ) AS maximum_event_timestamp_utc,
        min(staged.mag::NUMERIC) AS minimum_magnitude,
        max(staged.mag::NUMERIC) AS maximum_magnitude
    FROM earthquake_stage.stg_usgs_event AS staged
    WHERE staged.batch_id = :batch_id
),
warehouse_values AS (
    SELECT
        count(*) AS matched_warehouse_rows,
        min(event.event_timestamp_utc) AS minimum_event_timestamp_utc,
        max(event.event_timestamp_utc) AS maximum_event_timestamp_utc,
        min(event.magnitude) AS minimum_magnitude,
        max(event.magnitude) AS maximum_magnitude
    FROM earthquake_dw.fact_seismic_event AS event
    WHERE EXISTS (
        SELECT 1
        FROM earthquake_stage.stg_usgs_event AS staged
        WHERE staged.batch_id = :batch_id
          AND staged.id = event.usgs_event_id
    )
)
SELECT
    source_values.source_rows,
    warehouse_values.matched_warehouse_rows,
    source_values.minimum_event_timestamp_utc AS source_minimum_event_timestamp_utc,
    warehouse_values.minimum_event_timestamp_utc AS warehouse_minimum_event_timestamp_utc,
    source_values.maximum_event_timestamp_utc AS source_maximum_event_timestamp_utc,
    warehouse_values.maximum_event_timestamp_utc AS warehouse_maximum_event_timestamp_utc,
    source_values.minimum_magnitude AS source_minimum_magnitude,
    warehouse_values.minimum_magnitude AS warehouse_minimum_magnitude,
    source_values.maximum_magnitude AS source_maximum_magnitude,
    warehouse_values.maximum_magnitude AS warehouse_maximum_magnitude,
    CASE
        WHEN source_values.source_rows = warehouse_values.matched_warehouse_rows
         AND source_values.minimum_event_timestamp_utc
             IS NOT DISTINCT FROM warehouse_values.minimum_event_timestamp_utc
         AND source_values.maximum_event_timestamp_utc
             IS NOT DISTINCT FROM warehouse_values.maximum_event_timestamp_utc
         AND source_values.minimum_magnitude
             IS NOT DISTINCT FROM warehouse_values.minimum_magnitude
         AND source_values.maximum_magnitude
             IS NOT DISTINCT FROM warehouse_values.maximum_magnitude
            THEN 'PASS'
        ELSE 'FAIL'
    END AS reconciliation_status
FROM source_values
CROSS JOIN warehouse_values;

-- Source-to-current-fact event counts grouped by UTC calendar year.
WITH source_counts AS (
    SELECT
        EXTRACT(YEAR FROM (staged.time::TIMESTAMPTZ AT TIME ZONE 'UTC'))::INTEGER
            AS category,
        count(*) AS event_count
    FROM earthquake_stage.stg_usgs_event AS staged
    WHERE staged.batch_id = :batch_id
    GROUP BY 1
),
warehouse_counts AS (
    SELECT date_dimension.calendar_year::INTEGER AS category, count(*) AS event_count
    FROM earthquake_dw.fact_seismic_event AS event
    JOIN earthquake_dw.dim_date AS date_dimension
      ON date_dimension.date_sk = event.date_sk
    WHERE EXISTS (
        SELECT 1
        FROM earthquake_stage.stg_usgs_event AS staged
        WHERE staged.batch_id = :batch_id
          AND staged.id = event.usgs_event_id
    )
    GROUP BY 1
)
SELECT
    coalesce(source_counts.category, warehouse_counts.category) AS event_year_utc,
    coalesce(source_counts.event_count, 0) AS source_event_count,
    coalesce(warehouse_counts.event_count, 0) AS warehouse_event_count,
    CASE
        WHEN source_counts.event_count IS NOT DISTINCT FROM warehouse_counts.event_count
            THEN 'PASS'
        ELSE 'FAIL'
    END AS reconciliation_status
FROM source_counts
FULL OUTER JOIN warehouse_counts USING (category)
ORDER BY event_year_utc;

-- Counts grouped by event type.
WITH source_counts AS (
    SELECT coalesce(NULLIF(btrim(staged.type), ''), '(missing)') AS category,
           count(*) AS event_count
    FROM earthquake_stage.stg_usgs_event AS staged
    WHERE staged.batch_id = :batch_id
    GROUP BY 1
),
warehouse_counts AS (
    SELECT coalesce(event_type.event_type, '(missing)') AS category,
           count(*) AS event_count
    FROM earthquake_dw.fact_seismic_event AS event
    LEFT JOIN earthquake_dw.dim_event_type AS event_type
      ON event_type.event_type_sk = event.event_type_sk
    WHERE EXISTS (
        SELECT 1
        FROM earthquake_stage.stg_usgs_event AS staged
        WHERE staged.batch_id = :batch_id
          AND staged.id = event.usgs_event_id
    )
    GROUP BY 1
)
SELECT
    coalesce(source_counts.category, warehouse_counts.category) AS event_type,
    coalesce(source_counts.event_count, 0) AS source_event_count,
    coalesce(warehouse_counts.event_count, 0) AS warehouse_event_count,
    CASE
        WHEN source_counts.event_count IS NOT DISTINCT FROM warehouse_counts.event_count
            THEN 'PASS'
        ELSE 'FAIL'
    END AS reconciliation_status
FROM source_counts
FULL OUTER JOIN warehouse_counts USING (category)
ORDER BY event_type;

-- Counts grouped by magnitude band.
WITH source_counts AS (
    SELECT coalesce(NULLIF(btrim(staged.magnitudeband), ''), '(missing)') AS category,
           count(*) AS event_count
    FROM earthquake_stage.stg_usgs_event AS staged
    WHERE staged.batch_id = :batch_id
    GROUP BY 1
),
warehouse_counts AS (
    SELECT band.band_name AS category, count(*) AS event_count
    FROM earthquake_dw.fact_seismic_event AS event
    JOIN earthquake_dw.dim_magnitude_band AS band
      ON band.magnitude_band_sk = event.magnitude_band_sk
    WHERE EXISTS (
        SELECT 1
        FROM earthquake_stage.stg_usgs_event AS staged
        WHERE staged.batch_id = :batch_id
          AND staged.id = event.usgs_event_id
    )
    GROUP BY 1
)
SELECT
    coalesce(source_counts.category, warehouse_counts.category) AS magnitude_band,
    coalesce(source_counts.event_count, 0) AS source_event_count,
    coalesce(warehouse_counts.event_count, 0) AS warehouse_event_count,
    CASE
        WHEN source_counts.event_count IS NOT DISTINCT FROM warehouse_counts.event_count
            THEN 'PASS'
        ELSE 'FAIL'
    END AS reconciliation_status
FROM source_counts
FULL OUTER JOIN warehouse_counts USING (category)
ORDER BY magnitude_band;

-- Counts grouped by depth band.
WITH source_counts AS (
    SELECT coalesce(NULLIF(btrim(staged.depthband), ''), '(missing)') AS category,
           count(*) AS event_count
    FROM earthquake_stage.stg_usgs_event AS staged
    WHERE staged.batch_id = :batch_id
    GROUP BY 1
),
warehouse_counts AS (
    SELECT band.band_name AS category, count(*) AS event_count
    FROM earthquake_dw.fact_seismic_event AS event
    JOIN earthquake_dw.dim_depth_band AS band
      ON band.depth_band_sk = event.depth_band_sk
    WHERE EXISTS (
        SELECT 1
        FROM earthquake_stage.stg_usgs_event AS staged
        WHERE staged.batch_id = :batch_id
          AND staged.id = event.usgs_event_id
    )
    GROUP BY 1
)
SELECT
    coalesce(source_counts.category, warehouse_counts.category) AS depth_band,
    coalesce(source_counts.event_count, 0) AS source_event_count,
    coalesce(warehouse_counts.event_count, 0) AS warehouse_event_count,
    CASE
        WHEN source_counts.event_count IS NOT DISTINCT FROM warehouse_counts.event_count
            THEN 'PASS'
        ELSE 'FAIL'
    END AS reconciliation_status
FROM source_counts
FULL OUTER JOIN warehouse_counts USING (category)
ORDER BY depth_band;

-- Counts grouped by the exact Phase 2 RegionGroup values.
WITH source_counts AS (
    SELECT coalesce(NULLIF(btrim(staged.regiongroup), ''), '(missing)') AS category,
           count(*) AS event_count
    FROM earthquake_stage.stg_usgs_event AS staged
    WHERE staged.batch_id = :batch_id
    GROUP BY 1
),
warehouse_counts AS (
    SELECT region.region_name AS category, count(*) AS event_count
    FROM earthquake_dw.fact_seismic_event AS event
    JOIN earthquake_dw.dim_region AS region
      ON region.region_sk = event.region_sk
    WHERE region.region_scheme = 'phase2_region_group_v1'
      AND EXISTS (
          SELECT 1
          FROM earthquake_stage.stg_usgs_event AS staged
          WHERE staged.batch_id = :batch_id
            AND staged.id = event.usgs_event_id
      )
    GROUP BY 1
)
SELECT
    coalesce(source_counts.category, warehouse_counts.category) AS region_group,
    coalesce(source_counts.event_count, 0) AS source_event_count,
    coalesce(warehouse_counts.event_count, 0) AS warehouse_event_count,
    CASE
        WHEN source_counts.event_count IS NOT DISTINCT FROM warehouse_counts.event_count
            THEN 'PASS'
        ELSE 'FAIL'
    END AS reconciliation_status
FROM source_counts
FULL OUTER JOIN warehouse_counts USING (category)
ORDER BY region_group;

-- Report NULL preservation against this batch, not a hard-coded snapshot.
SELECT
    count(*) FILTER (WHERE nst IS NULL) AS missing_nst,
    count(*) FILTER (WHERE gap IS NULL) AS missing_gap,
    count(*) FILTER (WHERE dmin IS NULL) AS missing_dmin,
    count(*) FILTER (WHERE horizontal_error IS NULL) AS missing_horizontal_error,
    count(*) FILTER (WHERE magnitude_error IS NULL) AS missing_magnitude_error,
    count(*) FILTER (WHERE magnitude_nst IS NULL) AS missing_magnitude_nst
FROM earthquake_dw.fact_seismic_event AS event
WHERE EXISTS (
    SELECT 1
    FROM earthquake_stage.stg_usgs_event AS staged
    WHERE staged.batch_id = :batch_id
      AND staged.id = event.usgs_event_id
);

-- Compare every Region × UTC Date row and every stored daily measure, not just
-- the grand total. This catches allocation errors that offset in a sum.
WITH derived_daily AS (
    SELECT
        event.region_sk,
        event.date_sk,
        count(*)::BIGINT AS event_count,
        count(*) FILTER (WHERE event.is_strong_event)::BIGINT AS strong_event_count,
        count(*) FILTER (WHERE event.is_significant_event)::BIGINT AS significant_event_count,
        count(*) FILTER (WHERE event.is_shallow)::BIGINT AS shallow_event_count,
        sum(event.magnitude) AS magnitude_sum,
        count(event.magnitude)::BIGINT AS magnitude_valid_count,
        sum(event.depth_km) AS depth_sum_km,
        count(event.depth_km)::BIGINT AS depth_valid_count,
        min(event.magnitude) AS minimum_magnitude,
        max(event.magnitude) AS maximum_magnitude
    FROM earthquake_dw.fact_seismic_event AS event
    GROUP BY event.region_sk, event.date_sk
),
daily_comparison AS (
    SELECT
        coalesce(derived.region_sk, stored.region_sk) AS region_sk,
        coalesce(derived.date_sk, stored.date_sk) AS date_sk,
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
        stored.maximum_magnitude AS stored_maximum_magnitude,
        derived.region_sk IS NULL AS missing_derived_row,
        stored.region_sk IS NULL AS missing_stored_row
    FROM derived_daily AS derived
    FULL OUTER JOIN earthquake_dw.fact_region_daily_seismicity AS stored
      ON stored.region_sk = derived.region_sk
     AND stored.date_sk = derived.date_sk
),
daily_mismatches AS (
    SELECT *
    FROM daily_comparison
    WHERE missing_derived_row
       OR missing_stored_row
       OR derived_event_count IS DISTINCT FROM stored_event_count
       OR derived_strong_event_count IS DISTINCT FROM stored_strong_event_count
       OR derived_significant_event_count IS DISTINCT FROM stored_significant_event_count
       OR derived_shallow_event_count IS DISTINCT FROM stored_shallow_event_count
       OR derived_magnitude_sum IS DISTINCT FROM stored_magnitude_sum
       OR derived_magnitude_valid_count IS DISTINCT FROM stored_magnitude_valid_count
       OR derived_depth_sum_km IS DISTINCT FROM stored_depth_sum_km
       OR derived_depth_valid_count IS DISTINCT FROM stored_depth_valid_count
       OR derived_minimum_magnitude IS DISTINCT FROM stored_minimum_magnitude
       OR derived_maximum_magnitude IS DISTINCT FROM stored_maximum_magnitude
)
SELECT
    (SELECT count(*) FROM derived_daily) AS independently_derived_region_date_rows,
    (SELECT count(*) FROM earthquake_dw.fact_region_daily_seismicity)
        AS stored_region_date_rows,
    count(*) AS mismatched_region_date_rows,
    CASE WHEN count(*) = 0 THEN 'PASS' ELSE 'FAIL' END AS reconciliation_status
FROM daily_mismatches;

-- Details for each mismatch (normally zero rows).
WITH derived_daily AS (
    SELECT
        event.region_sk,
        event.date_sk,
        count(*)::BIGINT AS event_count,
        count(*) FILTER (WHERE event.is_strong_event)::BIGINT AS strong_event_count,
        count(*) FILTER (WHERE event.is_significant_event)::BIGINT AS significant_event_count,
        count(*) FILTER (WHERE event.is_shallow)::BIGINT AS shallow_event_count,
        sum(event.magnitude) AS magnitude_sum,
        count(event.magnitude)::BIGINT AS magnitude_valid_count,
        sum(event.depth_km) AS depth_sum_km,
        count(event.depth_km)::BIGINT AS depth_valid_count,
        min(event.magnitude) AS minimum_magnitude,
        max(event.magnitude) AS maximum_magnitude
    FROM earthquake_dw.fact_seismic_event AS event
    GROUP BY event.region_sk, event.date_sk
),
comparison AS (
    SELECT
        coalesce(derived.region_sk, stored.region_sk) AS region_sk,
        coalesce(derived.date_sk, stored.date_sk) AS date_sk,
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
SELECT
    region.region_name,
    date_dimension.date_value AS utc_date,
    comparison.derived_event_count,
    comparison.stored_event_count,
    comparison.derived_strong_event_count,
    comparison.stored_strong_event_count,
    comparison.derived_significant_event_count,
    comparison.stored_significant_event_count,
    comparison.derived_shallow_event_count,
    comparison.stored_shallow_event_count,
    comparison.derived_magnitude_sum,
    comparison.stored_magnitude_sum,
    comparison.derived_depth_sum_km,
    comparison.stored_depth_sum_km
FROM comparison
LEFT JOIN earthquake_dw.dim_region AS region
  ON region.region_sk = comparison.region_sk
LEFT JOIN earthquake_dw.dim_date AS date_dimension
  ON date_dimension.date_sk = comparison.date_sk
WHERE comparison.derived_event_count IS DISTINCT FROM comparison.stored_event_count
   OR comparison.derived_strong_event_count IS DISTINCT FROM comparison.stored_strong_event_count
   OR comparison.derived_significant_event_count IS DISTINCT FROM comparison.stored_significant_event_count
   OR comparison.derived_shallow_event_count IS DISTINCT FROM comparison.stored_shallow_event_count
   OR comparison.derived_magnitude_sum IS DISTINCT FROM comparison.stored_magnitude_sum
   OR comparison.derived_magnitude_valid_count IS DISTINCT FROM comparison.stored_magnitude_valid_count
   OR comparison.derived_depth_sum_km IS DISTINCT FROM comparison.stored_depth_sum_km
   OR comparison.derived_depth_valid_count IS DISTINCT FROM comparison.stored_depth_valid_count
   OR comparison.derived_minimum_magnitude IS DISTINCT FROM comparison.stored_minimum_magnitude
   OR comparison.derived_maximum_magnitude IS DISTINCT FROM comparison.stored_maximum_magnitude
ORDER BY region.region_name, date_dimension.date_value;

-- Grand-total check complements the per-group comparison above.
WITH totals AS (
    SELECT
        (SELECT count(*) FROM earthquake_dw.fact_seismic_event) AS event_fact_rows,
        (SELECT coalesce(sum(event_count), 0)
         FROM earthquake_dw.fact_region_daily_seismicity) AS daily_fact_event_total,
        (SELECT count(*) FROM earthquake_dw.fact_region_daily_seismicity)
            AS stored_daily_groups,
        (SELECT count(DISTINCT (region_sk, date_sk))
         FROM earthquake_dw.fact_seismic_event) AS event_fact_region_date_groups
)
SELECT
    event_fact_rows,
    daily_fact_event_total,
    stored_daily_groups,
    event_fact_region_date_groups,
    CASE
        WHEN event_fact_rows = daily_fact_event_total
         AND stored_daily_groups = event_fact_region_date_groups
            THEN 'PASS'
        ELSE 'FAIL'
    END AS reconciliation_status,
    CASE
        WHEN event_fact_rows = daily_fact_event_total
         AND stored_daily_groups = event_fact_region_date_groups
            THEN 'Grand totals and region-date group counts agree; per-group equality is reported above.'
        ELSE 'Fact and aggregate totals or region-date group counts differ.'
    END AS explanation
FROM totals;

-- Basic structural and threshold validation for stored daily counts.
SELECT
    count(*) AS stored_daily_groups,
    count(*) FILTER (WHERE event_count <= 0) AS invalid_zero_or_negative_days,
    count(*) FILTER (
        WHERE strong_event_count > event_count
           OR significant_event_count > event_count
           OR shallow_event_count > event_count
           OR significant_event_count > strong_event_count
    ) AS invalid_subcount_rows,
    CASE
        WHEN count(*) FILTER (WHERE event_count <= 0) = 0
         AND count(*) FILTER (
             WHERE strong_event_count > event_count
                OR significant_event_count > event_count
                OR shallow_event_count > event_count
                OR significant_event_count > strong_event_count
         ) = 0
            THEN 'PASS'
        ELSE 'FAIL'
    END AS reconciliation_status
FROM earthquake_dw.fact_region_daily_seismicity;
