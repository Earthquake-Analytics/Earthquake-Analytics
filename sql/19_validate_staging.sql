\set ON_ERROR_STOP on

SELECT set_config('earthquake.batch_id', :'batch_id', false);

-- This validation is read-only apart from the session setting above. It can
-- run before dimension loaders and is repeated inside the fact transaction.
DO $$
DECLARE
    requested_batch_id BIGINT :=
        current_setting('earthquake.batch_id')::BIGINT;
    staged_row RECORD;
    field_value RECORD;
    source_numeric NUMERIC;
    typed_numeric NUMERIC;
    parsed_timestamp TIMESTAMPTZ;
    validation_error TEXT;
    invalid_entry TEXT;
    invalid_values TEXT[] := ARRAY[]::TEXT[];
    invalid_count BIGINT;
    staged_count BIGINT;
    expected_count BIGINT;
BEGIN
    SELECT expected_row_count INTO expected_count
    FROM earthquake_dw.etl_batch_audit
    WHERE batch_id = requested_batch_id
      AND status = 'loading';

    IF NOT FOUND THEN
        RAISE EXCEPTION
            'Batch % is missing or is not in loading status',
            requested_batch_id;
    END IF;

    SELECT count(*) INTO staged_count
    FROM earthquake_stage.stg_usgs_event
    WHERE batch_id = requested_batch_id;

    IF staged_count = 0 THEN
        RAISE EXCEPTION 'Batch % has no staged rows', requested_batch_id;
    END IF;
    IF expected_count IS NOT NULL AND staged_count <> expected_count THEN
        RAISE EXCEPTION
            'Batch % expected % rows but staging contains %',
            requested_batch_id, expected_count, staged_count;
    END IF;

    FOR staged_row IN
        SELECT *
        FROM earthquake_stage.stg_usgs_event
        WHERE batch_id = requested_batch_id
        ORDER BY stage_row_id
    LOOP
        IF NULLIF(btrim(staged_row.id), '') IS NULL THEN
            invalid_values := array_append(
                invalid_values,
                format('event_id=%s field=id: required event ID is blank', staged_row.id)
            );
        END IF;

        FOR field_value IN
            SELECT *
            FROM (VALUES
                ('latitude', staged_row.latitude, 'NUMERIC(14,12)', TRUE),
                ('longitude', staged_row.longitude, 'NUMERIC(14,11)', TRUE),
                ('depth', staged_row.depth, 'NUMERIC(15,12)', TRUE),
                ('mag', staged_row.mag, 'NUMERIC(14,13)', TRUE),
                ('nst', staged_row.nst, 'INTEGER', FALSE),
                ('gap', staged_row.gap, 'NUMERIC(15,12)', FALSE),
                ('dmin', staged_row.dmin, 'NUMERIC(16,14)', FALSE),
                ('rms', staged_row.rms, 'NUMERIC(14,13)', FALSE),
                ('horizontalError', staged_row.horizontalerror, 'NUMERIC(16,14)', FALSE),
                ('depthError', staged_row.deptherror, 'NUMERIC(16,14)', FALSE),
                ('magError', staged_row.magerror, 'NUMERIC(15,14)', FALSE),
                ('magNst', staged_row.magnst, 'INTEGER', FALSE)
            ) AS numeric_fields(field_name, raw_value, target_type, is_required)
        LOOP
            IF NULLIF(btrim(field_value.raw_value), '') IS NULL THEN
                IF field_value.is_required THEN
                    invalid_values := array_append(
                        invalid_values,
                        format(
                            'event_id=%s field=%s: required numeric value is blank',
                            staged_row.id, field_value.field_name
                        )
                    );
                END IF;
                CONTINUE;
            END IF;

            IF btrim(field_value.raw_value) !~
                '^[+-]?([0-9]+([.][0-9]*)?|[.][0-9]+)([eE][+-]?[0-9]+)?$'
            THEN
                invalid_values := array_append(
                    invalid_values,
                    format(
                        'event_id=%s field=%s: nonblank value is not a finite decimal number',
                        staged_row.id, field_value.field_name
                    )
                );
                CONTINUE;
            END IF;

            BEGIN
                EXECUTE format(
                    'SELECT $1::NUMERIC, ($1::%s)::NUMERIC',
                    field_value.target_type
                )
                INTO source_numeric, typed_numeric
                USING btrim(field_value.raw_value);

                IF source_numeric <> typed_numeric THEN
                    invalid_values := array_append(
                        invalid_values,
                        format(
                            'event_id=%s field=%s: value %s changes to %s at type %s',
                            staged_row.id,
                            field_value.field_name,
                            field_value.raw_value,
                            typed_numeric,
                            field_value.target_type
                        )
                    );
                END IF;
                IF field_value.target_type = 'INTEGER' AND source_numeric < 0 THEN
                    invalid_values := array_append(
                        invalid_values,
                        format(
                            'event_id=%s field=%s: count-like value cannot be negative',
                            staged_row.id, field_value.field_name
                        )
                    );
                END IF;
            EXCEPTION
                WHEN invalid_text_representation
                  OR numeric_value_out_of_range
                THEN
                    GET STACKED DIAGNOSTICS validation_error = MESSAGE_TEXT;
                    invalid_values := array_append(
                        invalid_values,
                        format(
                            'event_id=%s field=%s: %s',
                            staged_row.id,
                            field_value.field_name,
                            validation_error
                        )
                    );
            END;
        END LOOP;

        FOR field_value IN
            SELECT *
            FROM (VALUES
                ('time', staged_row.time, TRUE),
                ('updated', staged_row.updated, FALSE)
            ) AS timestamp_fields(field_name, raw_value, is_required)
        LOOP
            IF NULLIF(btrim(field_value.raw_value), '') IS NULL THEN
                IF field_value.is_required THEN
                    invalid_values := array_append(
                        invalid_values,
                        format(
                            'event_id=%s field=%s: required timestamp is blank',
                            staged_row.id, field_value.field_name
                        )
                    );
                END IF;
                CONTINUE;
            END IF;

            IF btrim(field_value.raw_value) !~*
                '(Z|[+-][0-9]{2}:[0-9]{2})$'
            THEN
                invalid_values := array_append(
                    invalid_values,
                    format(
                        'event_id=%s field=%s: timestamp needs an explicit UTC marker or offset',
                        staged_row.id, field_value.field_name
                    )
                );
                CONTINUE;
            END IF;

            BEGIN
                EXECUTE 'SELECT $1::TIMESTAMPTZ'
                INTO parsed_timestamp
                USING btrim(field_value.raw_value);
            EXCEPTION
                WHEN invalid_text_representation
                  OR invalid_datetime_format
                  OR datetime_field_overflow
                THEN
                    GET STACKED DIAGNOSTICS validation_error = MESSAGE_TEXT;
                    invalid_values := array_append(
                        invalid_values,
                        format(
                            'event_id=%s field=%s: %s',
                            staged_row.id,
                            field_value.field_name,
                            validation_error
                        )
                    );
            END;
        END LOOP;

        FOR field_value IN
            SELECT *
            FROM (VALUES
                ('isShallow', staged_row.isshallow),
                ('isStrongEvent', staged_row.isstrongevent),
                ('isSignificantEvent', staged_row.issignificantevent)
            ) AS boolean_fields(field_name, raw_value)
        LOOP
            IF NULLIF(btrim(field_value.raw_value), '') IS NULL
               OR lower(btrim(field_value.raw_value)) NOT IN ('true', 'false')
            THEN
                invalid_values := array_append(
                    invalid_values,
                    format(
                        'event_id=%s field=%s: boolean must be true or false',
                        staged_row.id, field_value.field_name
                    )
                );
            END IF;
        END LOOP;

        FOR field_value IN
            SELECT *
            FROM (VALUES
                ('regionGroup', staged_row.regiongroup),
                ('MagnitudeBand', staged_row.magnitudeband),
                ('DepthBand', staged_row.depthband),
                ('QualityBand', staged_row.qualityband)
            ) AS required_fields(field_name, raw_value)
        LOOP
            IF NULLIF(btrim(field_value.raw_value), '') IS NULL THEN
                invalid_values := array_append(
                    invalid_values,
                    format(
                        'event_id=%s field=%s: required derived value is blank',
                        staged_row.id, field_value.field_name
                    )
                );
            END IF;
        END LOOP;
    END LOOP;

    invalid_count := coalesce(cardinality(invalid_values), 0);
    IF invalid_count > 0 THEN
        FOREACH invalid_entry IN ARRAY invalid_values
        LOOP
            RAISE NOTICE 'Invalid staging value: %', invalid_entry;
        END LOOP;
        RAISE EXCEPTION
            'Batch preflight found % invalid or lossy source values; no event fact or revision rows were modified',
            invalid_count;
    END IF;
END
$$;
