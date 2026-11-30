
#!/usr/bin/env bash
set -Eeuo pipefail

mkdir -p /logs /tmp/olap_exports

TIMESTAMP_UTC="$(date -u +%Y%m%dT%H%M%SZ)"
LOG_FILE="/logs/batch_loader_${TIMESTAMP_UTC}.log"

exec > >(tee -a "${LOG_FILE}") 2>&1

echo "=== Earthquake Analytics Docker Batch Loader ==="
echo "Timestamp (UTC): ${TIMESTAMP_UTC}"
echo "Target host: ${PGHOST}:${PGPORT} database=${PGDATABASE} user=${PGUSER}"

CURRENT_BATCH_ID=""

cleanup_on_error() {
    local exit_code=$?
    echo "[ERROR] Batch loader failed with exit code ${exit_code}."

    if [[ -n "${CURRENT_BATCH_ID}" ]]; then
        echo "[ERROR] Marking batch_id=${CURRENT_BATCH_ID} as failed if still loading..."

        psql -X -q -w -v ON_ERROR_STOP=1 \
            -v failed_batch_id="${CURRENT_BATCH_ID}" <<'SQL' || true
UPDATE earthquake_dw.etl_batch_audit
SET status = 'failed',
    completed_at = now(),
    error_message = 'Docker batch-loader execution failed; inspect container log.'
WHERE batch_id = :failed_batch_id
  AND status = 'loading';
SQL
    fi

    exit "${exit_code}"
}

trap cleanup_on_error ERR

echo "[1/7] Waiting for PostgreSQL health..."

READY=0

for attempt in $(seq 1 30); do
    if pg_isready -h "${PGHOST}" -p "${PGPORT}" -U "${PGUSER}" -d "${PGDATABASE}" >/dev/null 2>&1; then
        READY=1
        break
    fi

    echo "Waiting for PostgreSQL (${attempt}/30)..."
    sleep 2
done

if [[ "${READY}" -ne 1 ]]; then
    echo "[ERROR] PostgreSQL did not become ready in time."
    exit 1
fi

ACTUAL_DB="$(psql -X -q -w -t -A -v ON_ERROR_STOP=1 \
    -c "SELECT current_database();")"

if [[ "${ACTUAL_DB}" != "earthquake_analytics_test" ]]; then
    echo "[ERROR] Expected database 'earthquake_analytics_test', got '${ACTUAL_DB}'."
    exit 1
fi

echo "Connected to database '${ACTUAL_DB}'."

echo "[2/7] Creating schemas, audit, staging, dimensions, facts, constraints, and indexes..."

psql -X -w -v ON_ERROR_STOP=1 -f sql/00_create_schemas.sql
psql -X -w -v ON_ERROR_STOP=1 -f sql/01_create_audit_tables.sql
psql -X -w -v ON_ERROR_STOP=1 -f sql/02_create_staging_tables.sql
psql -X -w -v ON_ERROR_STOP=1 -f sql/03_create_dimensions.sql
psql -X -w -v ON_ERROR_STOP=1 -f sql/04_create_fact_tables.sql
psql -X -w -v ON_ERROR_STOP=1 -f sql/05_add_constraints_and_indexes.sql

CSV_PATH="data/processed/usgs_earthquakes_cleaned.csv"

if [[ ! -f "${CSV_PATH}" ]]; then
    echo "[ERROR] Cleaned dataset not found at ${CSV_PATH}."
    exit 1
fi

SOURCE_SHA256="$(sha256sum "${CSV_PATH}" | awk '{print $1}')"
CSV_DATA_ROWS="$(( $(wc -l < "${CSV_PATH}") - 1 ))"

echo "[3/7] Source file: ${CSV_PATH}"
echo "      SHA-256: ${SOURCE_SHA256}"
echo "      Data rows (excluding header): ${CSV_DATA_ROWS}"

if [[ "${CSV_DATA_ROWS}" -ne 14957 ]]; then
    echo "[ERROR] Expected 14957 rows in ${CSV_PATH}, found ${CSV_DATA_ROWS}."
    exit 1
fi

# Check whether this exact source file was successfully loaded before.
EXISTING_BATCH_ID="$(psql -X -q -w -t -A -v ON_ERROR_STOP=1 \
    -v sha="${SOURCE_SHA256}" <<'SQL'
SELECT coalesce(max(batch_id)::text, '')
FROM earthquake_dw.etl_batch_audit
WHERE source_sha256 = :'sha'
  AND status = 'succeeded';
SQL
)"

FACT_EVENT_ROWS="$(psql -X -q -w -t -A -v ON_ERROR_STOP=1 \
    -c "SELECT count(*) FROM earthquake_dw.fact_seismic_event;")"

FACT_DAILY_ROWS="$(psql -X -q -w -t -A -v ON_ERROR_STOP=1 \
    -c "SELECT count(*) FROM earthquake_dw.fact_region_daily_seismicity;")"

if [[ -n "${EXISTING_BATCH_ID}" && "${FACT_EVENT_ROWS}" -eq 14957 && "${FACT_DAILY_ROWS}" -eq 1709 ]]; then

    echo "[4/7] Snapshot SHA-256=${SOURCE_SHA256} already succeeded in batch_id=${EXISTING_BATCH_ID}."
    echo "      Verified existing counts: fact_seismic_event=${FACT_EVENT_ROWS}, fact_region_daily_seismicity=${FACT_DAILY_ROWS}."
    echo "      Skipping duplicate staging and fact reload."

    BATCH_ID="${EXISTING_BATCH_ID}"

else

    echo "[4/7] Preparing clean batch audit entry and staging load..."

    UNASSIGNED_STAGE_ROWS="$(psql -X -q -w -t -A -v ON_ERROR_STOP=1 \
        -c "SELECT count(*) FROM earthquake_stage.stg_usgs_event WHERE batch_id IS NULL;")"

    if [[ "${UNASSIGNED_STAGE_ROWS}" -gt 0 ]]; then
        echo "Cleaning ${UNASSIGNED_STAGE_ROWS} orphaned unassigned staging rows from an interrupted attempt..."

        psql -X -w -v ON_ERROR_STOP=1 \
            -c "DELETE FROM earthquake_stage.stg_usgs_event WHERE batch_id IS NULL;"
    fi

    # Mark any incomplete previous loading batches as failed.
    psql -X -w -v ON_ERROR_STOP=1 \
        -c "UPDATE earthquake_dw.etl_batch_audit
            SET status = 'failed',
                completed_at = now(),
                error_message = 'Aborted incomplete prior loading batch before retry.'
            WHERE status = 'loading';"

    SOURCE_FILTERS='{"starttime":"2024-01-01T00:00:00Z","endtime":"2025-12-31T23:59:59.999Z","date_range_utc":{"from_inclusive":"2024-01-01","through_inclusive":"2025-12-31"},"minmagnitude":4.5,"orderby":"time-asc","format":"csv","geographic_scope":"Global: no latitude or longitude bounds supplied; the API default scope is latitude -90 to 90 and longitude -180 to 180."}'

    # Create audit entry and capture ONLY the returned batch ID.
    BATCH_ID="$(psql -X -q -w -t -A -v ON_ERROR_STOP=1 \
        -v src_file="${CSV_PATH}" \
        -v sha="${SOURCE_SHA256}" \
        -v filters="${SOURCE_FILTERS}" \
        -v expected_rows="${CSV_DATA_ROWS}" <<'SQL'
INSERT INTO earthquake_dw.etl_batch_audit
    (source_file, source_sha256, extraction_timestamp_utc, source_url,
     source_filters, expected_row_count, status)
VALUES
    (:'src_file',
     :'sha',
     '2026-10-28T16:16:43Z',
     'https://earthquake.usgs.gov/fdsnws/event/1',
     :'filters'::jsonb,
     :expected_rows,
     'loading')
RETURNING batch_id;
SQL
    )"

    CURRENT_BATCH_ID="${BATCH_ID}"

    echo "Created etl_batch_audit batch_id=${BATCH_ID}."

    echo "Staging cleaned CSV into earthquake_stage.stg_usgs_event..."

    psql -X -w -v ON_ERROR_STOP=1 -v batch_id="${BATCH_ID}" <<'SQL'
\copy earthquake_stage.stg_usgs_event (time,latitude,longitude,depth,mag,magtype,nst,gap,dmin,rms,net,id,updated,place,type,horizontalerror,deptherror,magerror,magnst,status,locationsource,magsource,year,month,hour,depthband,magnitudeband,regiongroup,isshallow,isstrongevent,issignificantevent,daynightband,qualityband) FROM 'data/processed/usgs_earthquakes_cleaned.csv' WITH (FORMAT csv, HEADER true, NULL '')

UPDATE earthquake_stage.stg_usgs_event
SET batch_id = :batch_id
WHERE batch_id IS NULL;
SQL

    # Count staged rows for this batch.
    STAGED_ROWS="$(psql -X -q -w -t -A -v ON_ERROR_STOP=1 \
        -v batch_id="${BATCH_ID}" <<'SQL'
SELECT count(*)
FROM earthquake_stage.stg_usgs_event
WHERE batch_id = :batch_id;
SQL
    )"

    echo "Staged rows linked to batch_id=${BATCH_ID}: ${STAGED_ROWS}"

    if [[ "${STAGED_ROWS}" -ne "${CSV_DATA_ROWS}" ]]; then
        echo "[ERROR] Staged row count ${STAGED_ROWS} does not match expected ${CSV_DATA_ROWS}."
        exit 1
    fi

    echo "[5/7] Executing dimension and fact ETL loaders (batch_id=${BATCH_ID})..."

    psql -X -w -v ON_ERROR_STOP=1 -v batch_id="${BATCH_ID}" <<'SQL'
\i sql/10_load_date_time_dimensions.sql
\i sql/11_load_source_dimensions.sql
\i sql/12_load_location_region_dimensions.sql
\i sql/20_load_fact_seismic_event.sql
SQL

    CURRENT_BATCH_ID=""
fi

echo "[6/7] Installing optional reporting views and running reconciliation checks..."

psql -X -w -v ON_ERROR_STOP=1 -f sql/90_optional_views.sql

RECON_OUT="/tmp/reconciliation_${TIMESTAMP_UTC}.log"

psql -X -w -v ON_ERROR_STOP=1 \
    -v batch_id="${BATCH_ID}" \
    -f sql/30_reconciliation_checks.sql | tee "${RECON_OUT}"

if grep -q "FAIL" "${RECON_OUT}"; then
    echo "[ERROR] Reconciliation checks reported FAIL."
    exit 1
fi

echo "[7/7] Running OLAP validation, OLAP queries, and export parity comparison..."

psql -X -w -v ON_ERROR_STOP=1 -f sql/41_validate_olap.sql
psql -X -w -v ON_ERROR_STOP=1 -f sql/40_olap_analytics.sql
psql -X -w -v ON_ERROR_STOP=1 -f /docker/batch-loader/export_olap_linux.sql

EXPECTED_FILES=(
    "annual_trends.csv"
    "monthly_trends.csv"
    "region_daily_counts.csv"
    "region_month_summary.csv"
    "magnitude_distribution.csv"
    "depth_distribution.csv"
    "event_type_summary.csv"
    "date_drilldown_rollup.csv"
    "annual_region_pivot.csv"
    "event_dice_summary.csv"
)

for csv_file in "${EXPECTED_FILES[@]}"; do

    diff -u "/workspace/reports/olap_exports/${csv_file}" "/tmp/olap_exports/${csv_file}"

    echo "OLAP export parity PASS: ${csv_file}"

done

echo "=== Batch Loader & Validation Completed Successfully ==="
echo "Log saved to ${LOG_FILE}"
