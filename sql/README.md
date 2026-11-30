# PostgreSQL batch warehouse preparation

This folder contains a proposed, reproducible PostgreSQL implementation of the
project's **fact constellation (galaxy schema)**. The requested fact concepts
are `FactSeismicEvent` and `FactRegionDailySeismicity`; PostgreSQL identifiers
are lowercase and unquoted, so their table names are
`earthquake_dw.fact_seismic_event` and
`earthquake_dw.fact_region_daily_seismicity`.

The initial warehouse workflow was executed and reconciled in the disposable
`earthquake_analytics_test` database on PostgreSQL 18.6. Batch 1 loaded 14,957
unique event rows; the daily fact contains 1,709 Region × UTC Date rows. The
separate OLAP query, export, and Power BI instructions are in
[OLAP_README.md](OLAP_README.md).

## Source of truth and assumptions

- Load `data/processed/usgs_earthquakes_cleaned.csv`, not the raw Phase 1 CSV.
- The expected Phase 2 snapshot has 14,957 rows and 33 CSV columns. Its 22
  original source fields are followed by 11 documented derived fields.
- The Phase 1 source, extraction filters, and catalog-revision limitation are
  described in `docs/dataset_source.md`. Data-quality counts and derivation
  assumptions are in `reports/phase2_data_quality_report.md` and
  `reports/phase2_data_quality_report.json`.
- `region_group` is the existing Phase 2 `RegionGroup`. It is a coarse
  project-defined grouping, not an official tectonic region. The dimension has
  `region_scheme` and `region_code` so a later approved scheme can coexist.
  The current loader assigns the Phase 2 scheme; a future approved geographic
  classification can add new scheme members and change the region assignment
  step without changing the fact-table shape.
- UTC event-origin date is used for daily grouping.
- `is_strong_event` means magnitude >= 6; `is_significant_event` means
  magnitude >= 7; and `is_shallow` means depth < 70 km. These are documented
  project assumptions, not USGS classifications.
- Blank optional CSV values are imported as SQL `NULL`. They are never changed
  to zero.
- The cleaned CSV contains no tsunami field; no tsunami column is defined.
- `FactSeismicEvent` grain is one current row per USGS `id`. `FactRegionDailySeismicity`
  grain is one sparse row per observed Region × UTC Date.
- PostgreSQL types and constraints below assume a contemporary PostgreSQL
  release. No PostGIS extension is required.
- There is no separate assignment document in the inspected repository. The
  design follows the brief supplied in this chat and the project files listed
  above.

## Grain and measure classification

### Event fact

One current warehouse row per USGS catalog event ID. The unique event ID
prevents revisions from being counted as additional events.

| Measure | Classification | Use |
|---|---|---|
| `event_count` (= 1) | Additive | Sum for event counts. |
| `mag`, `depth` | Non-additive | Average or extrema are useful; a raw sum is not a meaningful event statistic. |
| `nst`, `mag_nst` | Additive counts, interpretation-dependent | Sums are arithmetically additive; document what catalogs/source types are included. |
| `gap`, `dmin`, `rms`, `horizontal_error`, `depth_error`, `mag_error` | Non-additive | Do not sum as if they were totals. |
| Event timestamp, coordinates, flags, and dimension keys | Descriptive/non-measure | Filter and group by them; do not aggregate as numeric measures. |

### Regional daily fact

One row for each Region × UTC Date combination with at least one current event.
No zero-event rows are stored.

| Measure | Classification | Use |
|---|---|---|
| `event_count`, strong/significant/shallow event counts | Additive | Sum across disjoint region-date groups. |
| `magnitude_sum`, `depth_sum`, their valid-value counts | Additive | Intermediate values used to calculate weighted averages. |
| `average_magnitude`, `average_depth` | Non-additive, derived | Calculate sum divided by valid-value count; never sum averages. |
| `minimum_magnitude`, `maximum_magnitude` | Non-additive | Combine with `MIN`/`MAX`, never `SUM`. |

There are no semi-additive measures in this event-and-flow design: the facts
record events and daily event aggregates, not balances or inventory snapshots
that should be summed across some dimensions but not time. If a later project
phase stores periodic catalog-state snapshots, those snapshot counts must be
reviewed as potentially semi-additive across time.

`20_load_fact_seismic_event.sql` runs the event upsert, revision-history write,
`21_refresh_fact_region_daily_seismicity.sql` rebuild, and final `succeeded`
audit update in one explicit transaction. `21_refresh_fact_region_daily_seismicity.sql`
is included by the event loader and must not be run separately. An event must
be assigned to exactly one region and one UTC date, so every event contributes
once. The aggregate rebuild removes old Region × Date contributions when a
revised event changes its date or region. The batch status and both facts
become visible together at commit.

## Folder, table, and key conventions

- Schemas: `earthquake_dw` for warehouse objects and `earthquake_stage` for
  load staging.
- Names: lowercase `snake_case`; no quoted identifiers.
- Dimension primary keys: generated `BIGINT` identity surrogate keys.
- Event business key: USGS `id` (`TEXT`), unique in the current event fact.
- Date business key: `date_value`; time business key: `hour_of_day`.
- Region business key: `(region_scheme, region_code)`.
- Location business key: JSON text of numeric latitude, numeric longitude, and
  place. This is a project matching key, not a USGS-issued location ID.
- Source-value columns not populated from a known value remain NULL.
- Stage columns are `TEXT` to avoid losing the original CSV spelling before
  validation/casting. Warehouse numeric and timestamp columns are typed.
- Numeric precision below was selected by scanning every nonblank numeric value
  in the current 14,957-row Phase 2 CSV. The chosen scales retain every
  fractional digit actually present, and the loader preflight compares each
  source value with its target-type cast before writing revisions or facts.
  If a future file exceeds these limits or would be rounded, the preflight
  reports the affected event IDs and stops.

| CSV field | Warehouse type | Observed maximum fractional digits |
|---|---:|---:|
| `latitude` | `NUMERIC(14,12)` | 12 |
| `longitude` | `NUMERIC(14,11)` | 11 |
| `depth` | `NUMERIC(15,12)` | 12 |
| `mag` | `NUMERIC(14,13)` | 13 |
| `gap` | `NUMERIC(15,12)` | 12 |
| `dmin` | `NUMERIC(16,14)` | 14 |
| `rms` | `NUMERIC(14,13)` | 13 |
| `horizontalError` | `NUMERIC(16,14)` | 14 |
| `depthError` | `NUMERIC(16,14)` | 14 |
| `magError` | `NUMERIC(15,14)` | 14 |
| `nst`, `magNst` | `INTEGER` | 0; observed as whole counts |

Other numeric counts and dimension bounds also use whole-number or exact
decimal types as appropriate. Regional `magnitude_sum` and `depth_sum_km`
retain the source scales (`NUMERIC(30,13)` and `NUMERIC(30,12)`) while leaving
ample integer digits for grouped totals.
- Date and hour dimensions are effectively Type 0 (calendar/hour definitions
  are fixed); categorical source dimensions use Type 1 behavior (one current
  label per source code). The region scheme is versioned by a new
  `region_scheme`/`region_code` member rather than silently relabeling the
  existing Phase 2 scheme. This initial design does not implement dimension
  Type 2 history.
- `dim_date` is role-played as the event date and optional updated date.
  `dim_catalog_source` is role-played as network, location source, and
  magnitude source.

## Files and execution order

The initial DDL run used `earthquake_analytics_test`; scripts `00` through `05`
completed and the expected objects were verified. For a separate, empty
disposable test database, execute these scripts once in order. Do not use these
examples to recreate or reset the existing warehouse:

```powershell
$psql = 'C:\Program Files\PostgreSQL\18\bin\psql.exe'
& $psql -X -w -U postgres -h localhost -p 5432 -d earthquake_analytics_test -v ON_ERROR_STOP=1 -f sql\00_create_schemas.sql
& $psql -X -w -U postgres -h localhost -p 5432 -d earthquake_analytics_test -v ON_ERROR_STOP=1 -f sql\01_create_audit_tables.sql
& $psql -X -w -U postgres -h localhost -p 5432 -d earthquake_analytics_test -v ON_ERROR_STOP=1 -f sql\02_create_staging_tables.sql
& $psql -X -w -U postgres -h localhost -p 5432 -d earthquake_analytics_test -v ON_ERROR_STOP=1 -f sql\03_create_dimensions.sql
& $psql -X -w -U postgres -h localhost -p 5432 -d earthquake_analytics_test -v ON_ERROR_STOP=1 -f sql\04_create_fact_tables.sql
& $psql -X -w -U postgres -h localhost -p 5432 -d earthquake_analytics_test -v ON_ERROR_STOP=1 -f sql\05_add_constraints_and_indexes.sql
```

`CREATE TABLE IF NOT EXISTS` makes initial setup repeatable when the object
already has the same definition; it does **not** migrate or alter an existing
table when a column type or constraint changes. The numeric definitions in
this revision require a fresh disposable test database, or an explicitly
reviewed migration before using a database created from the earlier draft.

For a reproducible snapshot load, open `psql` from the project root:

```powershell
& $psql -X -w -U postgres -h localhost -p 5432 -d earthquake_analytics_test -v ON_ERROR_STOP=1
```

Then in the `psql` prompt:

1. Make sure no unassigned rows remain in `earthquake_stage.stg_usgs_event`.
   Do not truncate prior audited rows; start a new batch.
2. The current Phase 2 CSV was verified to have SHA-256
   `a8600120f0e03672f85b7f88a94a74cf5a4a17a227acdea3433f19fade4a64c1`.
   Recompute it before loading using:

   ```powershell
   (Get-FileHash data\processed\usgs_earthquakes_cleaned.csv -Algorithm SHA256).Hash
   ```

   The extraction timestamp and filters below are from
   `data/raw/usgs_earthquakes_2024_2025_m4_5.metadata.json`. Recompute the hash
   and use that batch's actual metadata for later refreshed datasets.
3. Insert the batch audit row and capture its returned ID:

   ```sql
   INSERT INTO earthquake_dw.etl_batch_audit
       (source_file, source_sha256, extraction_timestamp_utc, source_url,
        source_filters, expected_row_count, status)
   VALUES
       ('data/processed/usgs_earthquakes_cleaned.csv',
        'a8600120f0e03672f85b7f88a94a74cf5a4a17a227acdea3433f19fade4a64c1',
        '2026-10-28T16:16:43Z',
        'https://earthquake.usgs.gov/fdsnws/event/1',
        '{"starttime":"2024-01-01T00:00:00Z","endtime":"2025-12-31T23:59:59.999Z","date_range_utc":{"from_inclusive":"2024-01-01","through_inclusive":"2025-12-31"},"minmagnitude":4.5,"orderby":"time-asc","format":"csv","geographic_scope":"Global: no latitude or longitude bounds supplied; the API default scope is latitude -90 to 90 and longitude -180 to 180."}',
        14957, 'loading')
   RETURNING batch_id \gset
   ```

4. Copy the file columns in the exact header order. `NULL ''` maps empty CSV
   fields to SQL NULL. The explicit column list omits staging-generated IDs and
   batch metadata:

   ```text
   \copy earthquake_stage.stg_usgs_event (time,latitude,longitude,depth,mag,magtype,nst,gap,dmin,rms,net,id,updated,place,type,horizontalerror,deptherror,magerror,magnst,status,locationsource,magsource,year,month,hour,depthband,magnitudeband,regiongroup,isshallow,isstrongevent,issignificantevent,daynightband,qualityband) FROM 'data/processed/usgs_earthquakes_cleaned.csv' WITH (FORMAT csv, HEADER true, NULL '')
   ```

5. Link only this newly copied batch's unassigned rows and verify the batch
   count before proceeding:

   ```sql
   UPDATE earthquake_stage.stg_usgs_event
   SET batch_id = :batch_id
   WHERE batch_id IS NULL;

   SELECT count(*) AS staged_rows
   FROM earthquake_stage.stg_usgs_event
   WHERE batch_id = :batch_id;
   ```

   The initial batch should contain 14,957 rows. Stop if that count differs;
   investigate instead of changing the expected count to force a pass.
   If assigning the batch reports an ID uniqueness conflict, do not delete
   conflicting records; inspect the source file for repeated IDs and resolve
   the batch as a data-quality failure.
   On a retry, **reuse the rows already staged for this batch**. Do not repeat
   `\copy` into the same `(batch_id, id)` keys. `\copy` the file only for a
   newly created batch; the unique constraint is intended to reject duplicate
   staging rows rather than silently accept them.
6. Run the dimension loaders, then the event loader, in this order and in the
   same `psql` session so `:batch_id` remains defined:

   ```text
   \i sql/10_load_date_time_dimensions.sql
   \i sql/11_load_source_dimensions.sql
   \i sql/12_load_location_region_dimensions.sql
   \i sql/20_load_fact_seismic_event.sql
   \i sql/30_reconciliation_checks.sql
   ```

   The first loader includes `19_validate_staging.sql` before writing calendar
   dimensions. The event loader repeats the same validation inside its
   transaction as a final guard before touching revisions or facts. It also
   includes the daily refresh using the `psql` command
   `\ir 21_refresh_fact_region_daily_seismicity.sql`; that include is relative
   to `20_load_fact_seismic_event.sql`. Do not run the refresh script on its
   own.

7. Optional reporting views can be installed after the tables and first load:

   ```text
   \i sql/90_optional_views.sql
   ```

The load scripts expect `batch_id` to be a psql variable from the `RETURNING
batch_id \gset` statement. `\set`, `\copy`, `\i`, `\ir`, and `\gset` are
**psql client commands**, not SQL statements to paste into a generic SQL
editor. In particular, `\copy` reads the CSV using the client process and its
working directory. SQL such as `INSERT`, `UPDATE`, `SELECT`, and `BEGIN` is
sent to PostgreSQL.

`19_validate_staging.sql` validates timestamps, numeric values, integer
counts, and booleans before the dimension loaders can cast source values.
`20_load_fact_seismic_event.sql` repeats these checks inside its transaction.
Any malformed or lossy value produces a notice identifying its event ID and
field, then aborts before event history or fact rows are changed. The loader
then records revisions, upserts current events, rebuilds
the daily fact, and marks the batch `succeeded`, all before one final commit.
`ON_ERROR_STOP` stops script processing on an error; it does **not** itself
roll back an open transaction.
The daily-refresh script checks a transaction-local marker set only by the
event loader and raises an error if it is invoked by itself.

If the initial preflight included by `10_load_date_time_dimensions.sql` fails,
it runs before that file opens a transaction and makes no permanent changes;
correct the staged data and rerun the loader without issuing `ROLLBACK`.

For an error after a loader has executed `BEGIN`—including any error in
`20_load_fact_seismic_event.sql` or its included daily refresh—issue
`ROLLBACK;` at the `psql` prompt before any retry or status update. The
transaction is aborted, so further SQL statements cannot proceed until rolled
back. After rollback, the event facts, change-history rows, daily aggregate
changes, and success status from that transaction are all undone together;
staged rows and previously committed dimension members remain. Diagnose the
reported error, then retry `\i sql/20_load_fact_seismic_event.sql` with the
same `batch_id` and staged rows. Do not repeat `\copy`. If the batch should not
be retried, mark it failed after any required rollback and investigation:

```sql
UPDATE earthquake_dw.etl_batch_audit
SET status = 'failed',
    completed_at = now(),
    error_message = '<brief explanation of the actual failure>'
WHERE batch_id = <recorded-batch-id>
  AND status = 'loading';
```

If the client disconnects while a transaction is open, PostgreSQL rolls back
that uncommitted transaction as the connection closes. Confirm the batch
status and current facts before deciding whether to retry.

## Revision handling

The event fact stores one current row per USGS event ID. For every incoming
snapshot, the event loader compares a hash of the staged source/derived fields
to the current fact row. A changed ID is written to
`earthquake_dw.event_change_history` with old/new payloads, the batch, and a
change timestamp, then the current fact row is updated. New IDs are inserted
once. This handles changed magnitude, location/region, or origin time without
creating duplicate events.

After changed rows have been upserted, the same transaction rebuilds the
complete sparse daily aggregate from the current event fact. This is
intentionally simple and safe for the current 14,957-event dataset. If the
warehouse grows substantially, record each changed event's old and new
region/date keys, delete just those affected Region × Date rows, and recompute
those groups from the current event fact. Do not add deltas to an existing
aggregate without first removing the old contribution.

The current source is a catalog snapshot, not a guaranteed transactional
change feed. Do not treat absence from one snapshot as a confirmed deletion.
Deletion/tombstone semantics and a verified incremental USGS query strategy
must be established before deleting warehouse events.

## Reconciliation and checks

`30_reconciliation_checks.sql` returns live status indicators and comparisons;
review its results rather than assuming a command's exit code proves the data
is correct. It checks missing staged IDs, retained warehouse-only IDs,
source-to-warehouse timestamp and magnitude ranges, counts by UTC year, event
type, magnitude band, depth band, and region, and a full Region × UTC Date
comparison of every daily measure. The grand-total test is supplementary and
does not replace the per-group comparison. A warehouse event absent from a
later input snapshot is reported for review, not deleted or treated as a
failure after a prior successful batch.

The Phase 2 report provides reference values for the original snapshot; they
are not results from a PostgreSQL run. When testing the initial snapshot,
compare query output with those source-side references:

- Raw/cleaned rows: 14,957; unique event IDs: 14,957; duplicates: zero.
- UTC event range: 2024-01-01 through 2025-12-31.
- Magnitude range: 4.5 through 8.8; no event below the 4.5 extraction filter.
- Year counts: 2024 = 6,397, 2025 = 8,560.
- Optional missing counts: `nst` 54, `gap` 57, `dmin` 57,
  `horizontalError` 57, `magError` 78, `magNst` 58.
- RegionGroup reference counts: Eastern Hemisphere=9,985;
  Western Hemisphere=4,633; Arctic=151; Antarctic/Southern Ocean=188.
- Phase 2 excluded zero records. The event fact should have 14,957 rows after
  the initial load.
- The sum of daily event counts should equal the event-fact row count, and
  every independently derived Region × UTC Date group and measure should
  match its stored aggregate.

Derived counts depend on the exact Phase 2 rules in the quality report. Source
data can later be revised by USGS, so future batches must be reconciled to
their own recorded file hash, metadata, filters, and row count rather than
hard-coded initial-snapshot totals.

## Verification scope and remaining limits

The documented initial workflow was executed against
`earthquake_analytics_test`: PostgreSQL 18.6 parsing/execution, staging,
dimension/fact loads, the included daily refresh, reconciliation, and optional
views. The initial reconciliation reported PASS, and the final state recorded
14,957 event rows, 1,709 daily rows, and batch 1 as `succeeded`. This evidence
applies to that initial snapshot only; it does not prove that future batches,
schema migrations, changed CSVs, or a production database will behave the
same. Reconcile every later batch against its own source hash and metadata.
