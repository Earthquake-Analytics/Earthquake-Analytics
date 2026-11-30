\set ON_ERROR_STOP on

DO $$
BEGIN
    IF current_setting('earthquake.atomic_load', true) IS DISTINCT FROM 'true' THEN
        RAISE EXCEPTION
            'Run this refresh through 20_load_fact_seismic_event.sql; standalone refresh is disabled';
    END IF;
END
$$;

SELECT set_config('earthquake.batch_id', :'batch_id', true);

-- Included by 20_load_fact_seismic_event.sql inside its transaction. The
-- rebuild removes old Region × Date contributions when a revision moves one.
DELETE FROM earthquake_dw.fact_region_daily_seismicity;

INSERT INTO earthquake_dw.fact_region_daily_seismicity (
    region_sk,
    date_sk,
    event_count,
    strong_event_count,
    significant_event_count,
    shallow_event_count,
    magnitude_sum,
    magnitude_valid_count,
    depth_sum_km,
    depth_valid_count,
    minimum_magnitude,
    maximum_magnitude,
    refreshed_at
)
SELECT
    event.region_sk,
    event.date_sk,
    count(*)::BIGINT,
    count(*) FILTER (WHERE event.is_strong_event)::BIGINT,
    count(*) FILTER (WHERE event.is_significant_event)::BIGINT,
    count(*) FILTER (WHERE event.is_shallow)::BIGINT,
    sum(event.magnitude),
    count(event.magnitude)::BIGINT,
    sum(event.depth_km),
    count(event.depth_km)::BIGINT,
    min(event.magnitude),
    max(event.magnitude),
    now()
FROM earthquake_dw.fact_seismic_event AS event
GROUP BY event.region_sk, event.date_sk;

-- A batch is complete only after both current events and daily aggregates exist.
UPDATE earthquake_dw.etl_batch_audit
SET status = 'succeeded',
    completed_at = now()
WHERE batch_id = :batch_id
  AND status = 'loading';

DO $$
DECLARE
    requested_batch_id BIGINT :=
        current_setting('earthquake.batch_id')::BIGINT;
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM earthquake_dw.etl_batch_audit
        WHERE batch_id = requested_batch_id
          AND status = 'succeeded'
    ) THEN
        RAISE EXCEPTION
            'Batch % was not in loading status; daily refresh is not marked complete',
            requested_batch_id;
    END IF;
END
$$;
