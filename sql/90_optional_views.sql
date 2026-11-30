\set ON_ERROR_STOP on

-- Convenient reporting view. Averages are computed from additive sums/counts,
-- never by summing or averaging precomputed regional averages.
CREATE OR REPLACE VIEW earthquake_dw.vw_region_daily_seismicity AS
SELECT
    region.region_scheme,
    region.region_code,
    region.region_name,
    date_dimension.date_value AS utc_date,
    daily.event_count,
    daily.strong_event_count,
    daily.significant_event_count,
    daily.shallow_event_count,
    daily.magnitude_sum / NULLIF(daily.magnitude_valid_count, 0)
        AS average_magnitude,
    daily.depth_sum_km / NULLIF(daily.depth_valid_count, 0)
        AS average_depth_km,
    daily.minimum_magnitude,
    daily.maximum_magnitude,
    daily.refreshed_at
FROM earthquake_dw.fact_region_daily_seismicity AS daily
JOIN earthquake_dw.dim_region AS region
  ON region.region_sk = daily.region_sk
JOIN earthquake_dw.dim_date AS date_dimension
  ON date_dimension.date_sk = daily.date_sk;

-- Event-level view keeps exact UTC timestamp and readable dimension labels.
CREATE OR REPLACE VIEW earthquake_dw.vw_seismic_event AS
SELECT
    event.usgs_event_id,
    event.event_timestamp_utc,
    event.magnitude,
    magnitude_type.magnitude_type_code,
    event.depth_km,
    region.region_scheme,
    region.region_name AS region_group,
    location.latitude,
    location.longitude,
    location.place,
    event_type.event_type,
    event_type.review_status,
    event.is_shallow,
    event.is_strong_event,
    event.is_significant_event,
    event.quality_band
FROM earthquake_dw.fact_seismic_event AS event
JOIN earthquake_dw.dim_region AS region
  ON region.region_sk = event.region_sk
LEFT JOIN earthquake_dw.dim_location AS location
  ON location.location_sk = event.location_sk
LEFT JOIN earthquake_dw.dim_magnitude_type AS magnitude_type
  ON magnitude_type.magnitude_type_sk = event.magnitude_type_sk
LEFT JOIN earthquake_dw.dim_event_type AS event_type
  ON event_type.event_type_sk = event.event_type_sk;
