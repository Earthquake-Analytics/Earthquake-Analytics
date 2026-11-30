\set ON_ERROR_STOP on
\ir 19_validate_staging.sql

BEGIN;

-- Generate the range for both role-playing date keys from UTC event/update times.
WITH batch_dates AS (
    SELECT min(source_date) AS first_date, max(source_date) AS last_date
    FROM (
        SELECT (s.time::TIMESTAMPTZ AT TIME ZONE 'UTC')::DATE AS source_date
        FROM earthquake_stage.stg_usgs_event AS s
        WHERE s.batch_id = :batch_id
        UNION ALL
        SELECT (NULLIF(btrim(s.updated), '')::TIMESTAMPTZ AT TIME ZONE 'UTC')::DATE
        FROM earthquake_stage.stg_usgs_event AS s
        WHERE s.batch_id = :batch_id
          AND NULLIF(btrim(s.updated), '') IS NOT NULL
    ) AS all_role_dates
)
INSERT INTO earthquake_dw.dim_date (
    date_value,
    calendar_year,
    calendar_quarter,
    calendar_month,
    day_of_month,
    iso_day_of_week
)
SELECT
    generated_date::DATE,
    EXTRACT(YEAR FROM generated_date)::SMALLINT,
    EXTRACT(QUARTER FROM generated_date)::SMALLINT,
    EXTRACT(MONTH FROM generated_date)::SMALLINT,
    EXTRACT(DAY FROM generated_date)::SMALLINT,
    EXTRACT(ISODOW FROM generated_date)::SMALLINT
FROM batch_dates
CROSS JOIN LATERAL generate_series(
    batch_dates.first_date::TIMESTAMP,
    batch_dates.last_date::TIMESTAMP,
    INTERVAL '1 day'
) AS dates(generated_date)
ON CONFLICT (date_value) DO NOTHING;

-- Exactly 24 UTC-hour members. The precise event timestamp remains on the fact.
INSERT INTO earthquake_dw.dim_time (hour_of_day, hour_label, day_night_band)
SELECT
    hour_value::SMALLINT,
    lpad(hour_value::TEXT, 2, '0') || ':00 UTC',
    CASE
        WHEN hour_value BETWEEN 6 AND 17 THEN 'Day (06:00-17:59 UTC)'
        ELSE 'Night (18:00-05:59 UTC)'
    END
FROM generate_series(0, 23) AS hours(hour_value)
ON CONFLICT (hour_of_day) DO NOTHING;

COMMIT;
