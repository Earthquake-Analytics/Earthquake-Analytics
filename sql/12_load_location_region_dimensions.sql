\set ON_ERROR_STOP on
BEGIN;

-- Load exactly the Phase 2 RegionGroup values. These are coarse project
-- classifications, not official tectonic regions.
INSERT INTO earthquake_dw.dim_region (
    region_scheme,
    region_code,
    region_name,
    region_definition
)
SELECT DISTINCT
    'phase2_region_group_v1',
    btrim(s.regiongroup),
    btrim(s.regiongroup),
    'Coarse project-defined Phase 2 RegionGroup; not an official tectonic region.'
FROM earthquake_stage.stg_usgs_event AS s
WHERE s.batch_id = :batch_id
  AND NULLIF(btrim(s.regiongroup), '') IS NOT NULL
ON CONFLICT (region_scheme, region_code) DO NOTHING;

-- Coordinates and place form a project matching key because USGS does not
-- supply a stable location identifier in this CSV.
WITH location_values AS (
    SELECT DISTINCT
        s.latitude::NUMERIC(14, 12) AS latitude,
        s.longitude::NUMERIC(14, 11) AS longitude,
        NULLIF(btrim(s.place), '') AS place
    FROM earthquake_stage.stg_usgs_event AS s
    WHERE s.batch_id = :batch_id
      AND NULLIF(btrim(s.latitude), '') IS NOT NULL
      AND NULLIF(btrim(s.longitude), '') IS NOT NULL
),
keyed_locations AS (
    SELECT
        jsonb_build_array(latitude, longitude, place)::TEXT AS location_business_key,
        latitude,
        longitude,
        place
    FROM location_values
)
INSERT INTO earthquake_dw.dim_location (
    location_business_key,
    latitude,
    longitude,
    place
)
SELECT
    location_business_key,
    latitude,
    longitude,
    place
FROM keyed_locations
ON CONFLICT (location_business_key) DO NOTHING;

COMMIT;
