-- Conformed dimensions are shared by both fact tables where applicable.

CREATE TABLE IF NOT EXISTS earthquake_dw.dim_date (
    date_sk BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    date_value DATE NOT NULL UNIQUE,
    calendar_year SMALLINT NOT NULL,
    calendar_quarter SMALLINT NOT NULL,
    calendar_month SMALLINT NOT NULL,
    day_of_month SMALLINT NOT NULL,
    iso_day_of_week SMALLINT NOT NULL,
    CONSTRAINT dim_date_quarter_valid CHECK (calendar_quarter BETWEEN 1 AND 4),
    CONSTRAINT dim_date_month_valid CHECK (calendar_month BETWEEN 1 AND 12),
    CONSTRAINT dim_date_day_valid CHECK (day_of_month BETWEEN 1 AND 31),
    CONSTRAINT dim_date_weekday_valid CHECK (iso_day_of_week BETWEEN 1 AND 7)
);

-- One row per UTC hour. Exact event time remains on the event fact.
CREATE TABLE IF NOT EXISTS earthquake_dw.dim_time (
    time_sk BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    hour_of_day SMALLINT NOT NULL UNIQUE,
    hour_label TEXT NOT NULL,
    day_night_band TEXT NOT NULL,
    CONSTRAINT dim_time_hour_valid CHECK (hour_of_day BETWEEN 0 AND 23),
    CONSTRAINT dim_time_day_night_valid
        CHECK (day_night_band IN ('Day (06:00-17:59 UTC)', 'Night (18:00-05:59 UTC)'))
);

-- A flexible code/scheme pair allows a future approved region classification
-- to coexist with the current coarse Phase 2 RegionGroup values.
CREATE TABLE IF NOT EXISTS earthquake_dw.dim_region (
    region_sk BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    region_scheme TEXT NOT NULL,
    region_code TEXT NOT NULL,
    region_name TEXT NOT NULL,
    region_definition TEXT NOT NULL,
    CONSTRAINT dim_region_scheme_code_unique UNIQUE (region_scheme, region_code)
);

-- The business key is a canonical JSON text tuple of coordinates and place.
-- It is project-defined: USGS does not provide a stable location identifier.
CREATE TABLE IF NOT EXISTS earthquake_dw.dim_location (
    location_sk BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    location_business_key TEXT NOT NULL UNIQUE,
    latitude NUMERIC(14, 12) NOT NULL,
    longitude NUMERIC(14, 11) NOT NULL,
    place TEXT,
    CONSTRAINT dim_location_latitude_valid CHECK (latitude BETWEEN -90 AND 90),
    CONSTRAINT dim_location_longitude_valid CHECK (longitude BETWEEN -180 AND 180)
);

CREATE TABLE IF NOT EXISTS earthquake_dw.dim_magnitude_band (
    magnitude_band_sk BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    band_name TEXT NOT NULL,
    lower_bound NUMERIC(4, 2) NOT NULL,
    upper_bound_exclusive NUMERIC(4, 2),
    definition_version TEXT NOT NULL,
    CONSTRAINT dim_magnitude_band_version_name_unique
        UNIQUE (definition_version, band_name),
    CONSTRAINT dim_magnitude_band_bounds_valid
        CHECK (upper_bound_exclusive IS NULL OR upper_bound_exclusive > lower_bound)
);

CREATE TABLE IF NOT EXISTS earthquake_dw.dim_depth_band (
    depth_band_sk BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    band_name TEXT NOT NULL,
    lower_bound_km NUMERIC(8, 3) NOT NULL,
    upper_bound_exclusive_km NUMERIC(8, 3),
    definition_version TEXT NOT NULL,
    CONSTRAINT dim_depth_band_version_name_unique
        UNIQUE (definition_version, band_name),
    CONSTRAINT dim_depth_band_bounds_valid
        CHECK (
            upper_bound_exclusive_km IS NULL
            OR upper_bound_exclusive_km > lower_bound_km
        )
);

CREATE TABLE IF NOT EXISTS earthquake_dw.dim_magnitude_type (
    magnitude_type_sk BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    magnitude_type_code TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS earthquake_dw.dim_event_type (
    event_type_sk BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    event_type_business_key TEXT NOT NULL UNIQUE,
    event_type TEXT NOT NULL,
    review_status TEXT
);

-- One conformed source-code dimension plays three roles in the event fact.
CREATE TABLE IF NOT EXISTS earthquake_dw.dim_catalog_source (
    catalog_source_sk BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_code TEXT NOT NULL UNIQUE
);
