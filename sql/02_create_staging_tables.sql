-- The source and derived CSV values are staged as text first. This preserves
-- their imported spelling until the warehouse loader validates/casts them.
-- CSV header order is intentionally represented by the README \copy list.
CREATE TABLE IF NOT EXISTS earthquake_stage.stg_usgs_event (
    stage_row_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    batch_id BIGINT,
    time TEXT,
    latitude TEXT,
    longitude TEXT,
    depth TEXT,
    mag TEXT,
    magtype TEXT,
    nst TEXT,
    gap TEXT,
    dmin TEXT,
    rms TEXT,
    net TEXT,
    id TEXT,
    updated TEXT,
    place TEXT,
    type TEXT,
    horizontalerror TEXT,
    deptherror TEXT,
    magerror TEXT,
    magnst TEXT,
    status TEXT,
    locationsource TEXT,
    magsource TEXT,
    year TEXT,
    month TEXT,
    hour TEXT,
    depthband TEXT,
    magnitudeband TEXT,
    regiongroup TEXT,
    isshallow TEXT,
    isstrongevent TEXT,
    issignificantevent TEXT,
    daynightband TEXT,
    qualityband TEXT,
    CONSTRAINT stg_usgs_event_batch_fk
        FOREIGN KEY (batch_id)
        REFERENCES earthquake_dw.etl_batch_audit (batch_id)
        ON DELETE RESTRICT,
    CONSTRAINT stg_usgs_event_batch_id_unique
        UNIQUE (batch_id, id)
);

CREATE INDEX IF NOT EXISTS stg_usgs_event_batch_idx
    ON earthquake_stage.stg_usgs_event (batch_id);
