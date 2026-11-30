\set ON_ERROR_STOP on
BEGIN;

INSERT INTO earthquake_dw.dim_magnitude_type (magnitude_type_code)
SELECT DISTINCT NULLIF(btrim(s.magtype), '')
FROM earthquake_stage.stg_usgs_event AS s
WHERE s.batch_id = :batch_id
  AND NULLIF(btrim(s.magtype), '') IS NOT NULL
ON CONFLICT (magnitude_type_code) DO NOTHING;

-- The pair is encoded as JSON text so a missing optional status is still
-- matched deterministically without relying on NULL-equality semantics.
INSERT INTO earthquake_dw.dim_event_type (
    event_type_business_key,
    event_type,
    review_status
)
SELECT DISTINCT
    jsonb_build_array(
        NULLIF(btrim(s.type), ''),
        NULLIF(btrim(s.status), '')
    )::TEXT,
    NULLIF(btrim(s.type), ''),
    NULLIF(btrim(s.status), '')
FROM earthquake_stage.stg_usgs_event AS s
WHERE s.batch_id = :batch_id
  AND NULLIF(btrim(s.type), '') IS NOT NULL
ON CONFLICT (event_type_business_key) DO NOTHING;

INSERT INTO earthquake_dw.dim_catalog_source (source_code)
SELECT source_code
FROM (
    SELECT NULLIF(btrim(s.net), '') AS source_code
    FROM earthquake_stage.stg_usgs_event AS s
    WHERE s.batch_id = :batch_id
    UNION
    SELECT NULLIF(btrim(s.locationsource), '')
    FROM earthquake_stage.stg_usgs_event AS s
    WHERE s.batch_id = :batch_id
    UNION
    SELECT NULLIF(btrim(s.magsource), '')
    FROM earthquake_stage.stg_usgs_event AS s
    WHERE s.batch_id = :batch_id
) AS source_values
WHERE source_code IS NOT NULL
ON CONFLICT (source_code) DO NOTHING;

-- Project-defined magnitude categories from the Phase 2 cleaning rules.
INSERT INTO earthquake_dw.dim_magnitude_band (
    band_name,
    lower_bound,
    upper_bound_exclusive,
    definition_version
)
VALUES
    ('Light (4.5-<5.0)', 4.50, 5.00, 'phase2_v1'),
    ('Moderate (5.0-<6.0)', 5.00, 6.00, 'phase2_v1'),
    ('Strong (6.0-<7.0)', 6.00, 7.00, 'phase2_v1'),
    ('Major (7.0-<8.0)', 7.00, 8.00, 'phase2_v1'),
    ('Great (>=8.0)', 8.00, NULL, 'phase2_v1')
ON CONFLICT (definition_version, band_name) DO NOTHING;

-- Project-defined depth categories from the Phase 2 cleaning rules.
INSERT INTO earthquake_dw.dim_depth_band (
    band_name,
    lower_bound_km,
    upper_bound_exclusive_km,
    definition_version
)
VALUES
    ('Shallow (<70 km)', 0.000, 70.000, 'phase2_v1'),
    ('Intermediate (70-300 km)', 70.000, 300.001, 'phase2_v1'),
    ('Deep (>300 km)', 300.001, NULL, 'phase2_v1')
ON CONFLICT (definition_version, band_name) DO NOTHING;

COMMIT;
