\set ON_ERROR_STOP on

DO $$
BEGIN
    IF current_database() <> 'earthquake_analytics_test' THEN
        RAISE EXCEPTION
            'OLAP queries are restricted to earthquake_analytics_test; current database is %',
            current_database();
    END IF;
END
$$;

-- Annual roll-up. The event fact is the source for event-level measures.
SELECT
    date_dimension.calendar_year AS event_year_utc,
    count(*) AS event_count,
    count(*) FILTER (WHERE event.is_strong_event) AS strong_event_count,
    count(*) FILTER (WHERE event.is_significant_event) AS significant_event_count,
    count(*) FILTER (WHERE event.is_shallow) AS shallow_event_count,
    round(avg(event.magnitude), 4) AS average_magnitude,
    max(event.magnitude) AS maximum_magnitude,
    round(avg(event.depth_km), 3) AS average_depth_km
FROM earthquake_dw.fact_seismic_event AS event
JOIN earthquake_dw.dim_date AS date_dimension
  ON date_dimension.date_sk = event.date_sk
GROUP BY date_dimension.calendar_year
ORDER BY date_dimension.calendar_year;

-- Month-level trend, grouped by the UTC event-origin date dimension.
SELECT
    date_dimension.calendar_year AS event_year_utc,
    date_dimension.calendar_month AS event_month_utc,
    min(date_dimension.date_value) AS month_start_utc,
    count(*) AS event_count,
    round(avg(event.magnitude), 4) AS average_magnitude,
    max(event.magnitude) AS maximum_magnitude,
    round(avg(event.depth_km), 3) AS average_depth_km,
    count(*) FILTER (WHERE event.is_strong_event) AS strong_event_count,
    count(*) FILTER (WHERE event.is_significant_event) AS significant_event_count
FROM earthquake_dw.fact_seismic_event AS event
JOIN earthquake_dw.dim_date AS date_dimension
  ON date_dimension.date_sk = event.date_sk
GROUP BY date_dimension.calendar_year, date_dimension.calendar_month
ORDER BY event_year_utc, event_month_utc;

-- Region × UTC Date grain from the already-aggregated daily fact. Do not join
-- this fact to the event fact for ordinary event counts.
SELECT
    date_dimension.date_value AS utc_date,
    date_dimension.calendar_year AS event_year_utc,
    date_dimension.calendar_month AS event_month_utc,
    region.region_name AS region_group,
    daily.event_count,
    daily.strong_event_count,
    daily.significant_event_count,
    daily.shallow_event_count,
    round(daily.magnitude_sum / NULLIF(daily.magnitude_valid_count, 0), 4)
        AS average_magnitude,
    daily.minimum_magnitude,
    daily.maximum_magnitude
FROM earthquake_dw.fact_region_daily_seismicity AS daily
JOIN earthquake_dw.dim_date AS date_dimension
  ON date_dimension.date_sk = daily.date_sk
JOIN earthquake_dw.dim_region AS region
  ON region.region_sk = daily.region_sk
ORDER BY date_dimension.date_value, region.region_name;

-- Magnitude band distribution by year.
SELECT
    date_dimension.calendar_year AS event_year_utc,
    band.band_name AS magnitude_band,
    count(*) AS event_count,
    round(100.0 * count(*) / sum(count(*)) OVER
        (PARTITION BY date_dimension.calendar_year), 2) AS percent_of_year
FROM earthquake_dw.fact_seismic_event AS event
JOIN earthquake_dw.dim_date AS date_dimension
  ON date_dimension.date_sk = event.date_sk
JOIN earthquake_dw.dim_magnitude_band AS band
  ON band.magnitude_band_sk = event.magnitude_band_sk
GROUP BY date_dimension.calendar_year, band.band_name
ORDER BY event_year_utc, band.band_name;

-- Depth band distribution by year.
SELECT
    date_dimension.calendar_year AS event_year_utc,
    band.band_name AS depth_band,
    count(*) AS event_count,
    round(100.0 * count(*) / sum(count(*)) OVER
        (PARTITION BY date_dimension.calendar_year), 2) AS percent_of_year
FROM earthquake_dw.fact_seismic_event AS event
JOIN earthquake_dw.dim_date AS date_dimension
  ON date_dimension.date_sk = event.date_sk
JOIN earthquake_dw.dim_depth_band AS band
  ON band.depth_band_sk = event.depth_band_sk
GROUP BY date_dimension.calendar_year, band.band_name
ORDER BY event_year_utc, band.band_name;

-- Regional comparisons by year and month. Magnitude is non-additive, so use
-- AVG/MAX on the event fact instead of summing regional averages.
SELECT
    date_dimension.calendar_year AS event_year_utc,
    date_dimension.calendar_month AS event_month_utc,
    region.region_name AS region_group,
    count(*) AS event_count,
    round(avg(event.magnitude), 4) AS average_magnitude,
    max(event.magnitude) AS maximum_magnitude,
    round(avg(event.depth_km), 3) AS average_depth_km
FROM earthquake_dw.fact_seismic_event AS event
JOIN earthquake_dw.dim_date AS date_dimension
  ON date_dimension.date_sk = event.date_sk
JOIN earthquake_dw.dim_region AS region
  ON region.region_sk = event.region_sk
GROUP BY date_dimension.calendar_year, date_dimension.calendar_month,
         region.region_name
ORDER BY event_year_utc, event_month_utc, region.region_name;

-- Event-type comparison by year, with region and magnitude band for dice-style
-- filtering and grouping.
SELECT
    date_dimension.calendar_year AS event_year_utc,
    coalesce(event_type.event_type, '(missing)') AS event_type,
    region.region_name AS region_group,
    magnitude_band.band_name AS magnitude_band,
    count(*) AS event_count,
    round(avg(event.magnitude), 4) AS average_magnitude,
    max(event.magnitude) AS maximum_magnitude
FROM earthquake_dw.fact_seismic_event AS event
JOIN earthquake_dw.dim_date AS date_dimension
  ON date_dimension.date_sk = event.date_sk
JOIN earthquake_dw.dim_region AS region
  ON region.region_sk = event.region_sk
JOIN earthquake_dw.dim_magnitude_band AS magnitude_band
  ON magnitude_band.magnitude_band_sk = event.magnitude_band_sk
LEFT JOIN earthquake_dw.dim_event_type AS event_type
  ON event_type.event_type_sk = event.event_type_sk
GROUP BY date_dimension.calendar_year, event_type.event_type,
         region.region_name, magnitude_band.band_name
ORDER BY event_year_utc, event_type, region_group, magnitude_band;

-- Drill-down/roll-up from year to month to day. GROUPING() distinguishes
-- subtotal NULLs from actual NULL dimension values.
SELECT
    CASE
        WHEN GROUPING(date_dimension.calendar_month) = 1 THEN 'year'
        WHEN GROUPING(date_dimension.day_of_month) = 1 THEN 'month'
        ELSE 'day'
    END AS period_level,
    date_dimension.calendar_year AS event_year_utc,
    CASE WHEN GROUPING(date_dimension.calendar_month) = 0
         THEN date_dimension.calendar_month END AS event_month_utc,
    CASE WHEN GROUPING(date_dimension.day_of_month) = 0
         THEN date_dimension.date_value END AS utc_date,
    count(*) AS event_count,
    round(avg(event.magnitude), 4) AS average_magnitude,
    max(event.magnitude) AS maximum_magnitude
FROM earthquake_dw.fact_seismic_event AS event
JOIN earthquake_dw.dim_date AS date_dimension
  ON date_dimension.date_sk = event.date_sk
GROUP BY GROUPING SETS (
    (date_dimension.calendar_year),
    (date_dimension.calendar_year, date_dimension.calendar_month),
    (date_dimension.calendar_year, date_dimension.calendar_month,
     date_dimension.day_of_month, date_dimension.date_value)
)
ORDER BY event_year_utc, event_month_utc NULLS FIRST, utc_date NULLS FIRST;

-- Pivot-style annual counts across the four current project RegionGroup values.
-- These labels are coarse Phase 2 classifications, not tectonic regions.
SELECT
    date_dimension.calendar_year AS event_year_utc,
    count(*) AS total_event_count,
    count(*) FILTER (WHERE region.region_name = 'Eastern Hemisphere')
        AS eastern_hemisphere_event_count,
    count(*) FILTER (WHERE region.region_name = 'Western Hemisphere')
        AS western_hemisphere_event_count,
    count(*) FILTER (WHERE region.region_name = 'Arctic')
        AS arctic_event_count,
    count(*) FILTER (WHERE region.region_name = 'Antarctic/Southern Ocean')
        AS antarctic_southern_ocean_event_count
FROM earthquake_dw.fact_seismic_event AS event
JOIN earthquake_dw.dim_date AS date_dimension
  ON date_dimension.date_sk = event.date_sk
JOIN earthquake_dw.dim_region AS region
  ON region.region_sk = event.region_sk
GROUP BY date_dimension.calendar_year
ORDER BY event_year_utc;

-- Example slice: 2025 only. Example dice: 2025, one region, one event type,
-- and selected magnitude bands; edit predicates for interactive exploration.
SELECT
    date_dimension.calendar_year AS event_year_utc,
    region.region_name AS region_group,
    coalesce(event_type.event_type, '(missing)') AS event_type,
    magnitude_band.band_name AS magnitude_band,
    depth_band.band_name AS depth_band,
    count(*) AS event_count,
    round(avg(event.magnitude), 4) AS average_magnitude,
    max(event.magnitude) AS maximum_magnitude
FROM earthquake_dw.fact_seismic_event AS event
JOIN earthquake_dw.dim_date AS date_dimension
  ON date_dimension.date_sk = event.date_sk
JOIN earthquake_dw.dim_region AS region
  ON region.region_sk = event.region_sk
JOIN earthquake_dw.dim_magnitude_band AS magnitude_band
  ON magnitude_band.magnitude_band_sk = event.magnitude_band_sk
JOIN earthquake_dw.dim_depth_band AS depth_band
  ON depth_band.depth_band_sk = event.depth_band_sk
LEFT JOIN earthquake_dw.dim_event_type AS event_type
  ON event_type.event_type_sk = event.event_type_sk
WHERE date_dimension.calendar_year = 2025
  AND region.region_name = 'Western Hemisphere'
  AND coalesce(event_type.event_type, '(missing)') = 'earthquake'
  AND magnitude_band.band_name IN ('Strong (6.0-<7.0)', 'Major (7.0-<8.0)')
GROUP BY date_dimension.calendar_year, region.region_name,
         event_type.event_type, magnitude_band.band_name, depth_band.band_name
ORDER BY magnitude_band.band_name, depth_band.band_name;
