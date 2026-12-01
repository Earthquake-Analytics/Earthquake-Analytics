# Earthquake and Seismic Event Analytics

This project contains staged work for a USGS seismic-event analytics pipeline:
catalog extraction and curation, a PostgreSQL batch warehouse, OLAP analysis,
Power BI preparation, and exploratory regression. See each phase below for
what is implemented and how to reproduce it.

## Requirements

- Python 3.12 or newer (the project was set up with Python 3.14.7).
- Network access to the USGS FDSN Event Web Service.
- The Phase 1 downloader uses only the Python standard library.
- Phase 2 and Part G use pandas, NumPy, matplotlib, and scikit-learn. These
  packages are installed in the project-local `.venv`; if you recreate the
  environment, install them with
  `.\.venv\Scripts\python.exe -m pip install pandas numpy matplotlib scikit-learn`.
- Part H also uses mlxtend and seaborn; if recreating the environment, add
  `mlxtend seaborn` to that pip install command.

## Setup

The repository includes a project-local `.venv`. To recreate it if needed:

```powershell
py -3.14 -m venv .venv
```

Activate it in PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks activation, use the environment's Python executable
directly as shown below.

## Download Phase 1 data

From the project root:

```powershell
.\.venv\Scripts\python.exe src\download_usgs_data.py
```

The script requests events from 2024-01-01 through 2025-12-31 UTC with minimum
magnitude 4.5, checks the USGS count endpoint, downloads CSV using offset
pagination if required, and validates the complete result before saving.

Output files:

- `data/raw/usgs_earthquakes_2024_2025_m4_5.csv`
- `data/raw/usgs_earthquakes_2024_2025_m4_5.metadata.json`

See [docs/dataset_source.md](docs/dataset_source.md) for source filters,
extraction details, and limitations.

## Phase 2: profile, clean, and explore

Run the Phase 2 analysis with the existing local environment:

```powershell
.\.venv\Scripts\python.exe src\profile_and_clean_data.py
```

The script reads the Phase 1 raw CSV without modifying it. It writes the
separate cleaned dataset to
`data/processed/usgs_earthquakes_cleaned.csv`, the machine-readable and
readable quality reports to `reports/`, and magnitude, time, depth, and
geographic EDA charts to `reports/figures/`. Missing optional source values
remain blank; the script does not impute them. The report lists any exclusions
and documents the assumptions used for derived attributes such as event bands
and region grouping.

## Part G: exploratory regression analysis

Run the magnitude-estimation experiment from the project root:

```powershell
.\.venv\Scripts\python.exe src\regression_analysis.py
```

The script reads `data/processed/usgs_earthquakes_cleaned.csv` without changing
it, trains on UTC 2024 events, and evaluates on the 2025 holdout. It compares a
training-mean baseline, Simple Linear Regression, Multiple Linear Regression,
Ridge regression, and Random Forest using MAE, MSE, RMSE, and R². The simple
model uses depth; the multiple models use depth, latitude, longitude, catalog
quality descriptors (`nst`, `gap`, `rms`), region group, event type, and
network. The script also exports linear coefficients, residual diagnostics,
numeric VIF values, and an exploratory heteroscedasticity diagnostic.
Magnitude-derived fields and `magType` are excluded to reduce direct target
leakage.
This is retrospective estimation for events already present in a catalog
filtered to magnitude 4.5 or greater—not earthquake prediction or warning.

Generated outputs:

- `reports/regression_analysis.md` — results and interpretation.
- `reports/regression_analysis.json` — machine-readable metrics and metadata.
- `reports/figures/regression_actual_vs_predicted.svg` — holdout diagnostic.
- `reports/figures/regression_residual_diagnostics.svg` — residual variance
  and fitted-value diagnostics.

The `nst`, `gap`, and `rms` fields are catalog/measurement-quality descriptors;
they can improve retrospective estimation but should not be interpreted as
pre-event earthquake forecasting features. Coefficients and associations are
not causal findings.

## Part H: association rule mining

Run the Apriori workflow from the project root:

```powershell
.\.venv\Scripts\python.exe src\association_mining\association_rules.py
```

The script treats each cleaned catalog event as a transaction of categorical
`field=value` items: `DepthBand`, `MagnitudeBand`, `RegionGroup`,
`DayNightBand`, `QualityBand`, `type`, and `net`. It one-hot encodes these
items, tests support and confidence thresholds, limits itemsets to three
items, and exports up to 100 rules ranked by lift, confidence, and support.
Missing category values are represented explicitly. The notebook at
`notebooks/association_mining/association_rule_mining.ipynb` runs the same
script and previews its results.

Outputs are written to `reports/association_mining/`: `association_rules.csv`,
`association_summary.md`, `association_metrics.json`, and charts showing item
support, threshold counts, and strongest rules. The summary records actual
transaction/itemset/rule counts and explains support, confidence, and lift.
These retrospective catalog associations are not causal findings and cannot
predict earthquakes.

## Part I: decision tree classification

Run the DecisionTreeClassifier analysis from the project root:

```powershell
.\.venv\Scripts\python.exe src\decision_tree\decision_tree_analysis.py
```

The model classifies recorded events into `MagnitudeBand` using depth,
coordinates, `Month`, `Hour`, `type`, `net`, `RegionGroup`, and `DayNightBand`.
It excludes magnitude and target-derived flags, fits imputing/one-hot
preprocessing inside cross-validation, handles unknown categories, and tunes
tree parameters using stratified cross-validation before a stratified
train/test evaluation. Because `Great (>=8.0)` has only one record, that record
is kept in training; its holdout performance cannot be evaluated.

The script writes metrics, a class-wise summary, confusion matrix, feature
importance chart, and tree visualization to `reports/decision_tree/`; the
trained pipeline and metadata are saved to `models/decision_tree/`. The
notebook at `notebooks/decision_tree/decision_tree_analysis.ipynb` runs the
same workflow and displays results. This classifies cataloged events; it does
not predict future earthquakes.

## Part J: architecture evaluation

The architecture comparison, measured PostgreSQL snapshot evidence,
recommendation, and remaining distributed/streaming expansion options are in
[docs/architecture_evaluation.md](docs/architecture_evaluation.md). It
includes the [current batch](diagrams/part_j_batch_architecture.svg),
[local distributed prototype](diagrams/part_j_distributed_architecture.svg),
and [local streaming prototype](diagrams/part_j_streaming_architecture.svg)
diagrams.
The current-state audit, Docker profile architecture, and verified status of
the distributed and streaming demonstrations are recorded in
[reports/docker_warehouse_current_state_audit.md](reports/docker_warehouse_current_state_audit.md).

## Phase 3: PostgreSQL batch warehouse

The approved fact constellation design, DDL, load runbook, and execution
history are in [sql/README.md](sql/README.md). The test warehouse has one
current event row per USGS ID and a sparse Region × UTC Date aggregate.

## OLAP analytics and Power BI preparation

The OLAP query set, repeatable database validation, CSV export guide, and
Power BI connection instructions are in [sql/OLAP_README.md](sql/OLAP_README.md).
The queries use `earthquake_analytics_test`; generated Power BI CSV summaries
are saved under `reports/olap_exports/`, and actual initial-snapshot findings
are documented in `reports/olap_findings.md`.
The professor-ready three-page PDF summary is
[reports/earthquake_olap_results.pdf](reports/earthquake_olap_results.pdf).
It is generated from the existing OLAP exports without connecting to
PostgreSQL:

```powershell
.\.venv\Scripts\python.exe src\create_olap_results_pdf.py
```

For the manual three-page Power BI build, use the [dashboard implementation
guide](docs/powerbi_dashboard_guide.md). It documents exact PostgreSQL tables,
relationships, DAX measures, visual layouts, refresh instructions, and
validation targets. No `.pbix` dashboard has been created or tested.
The concise desktop build and reconciliation steps are in
[reports/powerbi_build_checklist.md](reports/powerbi_build_checklist.md).

### Interactive project demonstration dashboard

A separate local Streamlit dashboard presents the existing project data,
warehouse designs, implemented mining/regression results, saved decision-tree
model, and EDA. It does not connect to PostgreSQL or expose a database/OLAP
page. It does not replace the Power BI work or provide a live view of the
separate Docker distributed/streaming prototypes.
Review the initial-state
[dashboard implementation audit](reports/dashboard_implementation_audit.md)
and [dashboard setup guide](docs/PROJECT_DEMONSTRATION_DASHBOARD_GUIDE.md).
The latest interpreter, package, native-extension, and page checks are in the
[dashboard runtime validation report](reports/dashboard_runtime_validation.md).

Install the dashboard dependencies in a separate Python 3.13 environment so
the existing analysis environment remains unchanged, then run from the project
root:

```powershell
if (-not (Test-Path '.\.venv-dashboard\Scripts\python.exe')) {
    py -3.13 -m venv .venv-dashboard
}
$python = '.\.venv-dashboard\Scripts\python.exe'
& $python -m pip install -r requirements-dashboard.txt
& $python -m streamlit run dashboard\app.py
```

Database credentials are optional and belong in an ignored local `.env` file
copied from `.env.example`. The dashboard enforces read-only PostgreSQL
transactions and does not create or modify database objects.

To reproduce the validation, run the queries, and export the summaries from
PowerShell at the project root:

```powershell
$psql = 'C:\Program Files\PostgreSQL\18\bin\psql.exe'
& $psql -X -w -U postgres -h localhost -p 5432 -d earthquake_analytics_test -v ON_ERROR_STOP=1 -f sql\41_validate_olap.sql
& $psql -X -w -U postgres -h localhost -p 5432 -d earthquake_analytics_test -v ON_ERROR_STOP=1 -f sql\40_olap_analytics.sql
New-Item -ItemType Directory -Force reports\olap_exports | Out-Null
& $psql -X -w -U postgres -h localhost -p 5432 -d earthquake_analytics_test -v ON_ERROR_STOP=1 -f sql\42_export_powerbi.sql
```

### Finish the dashboard manually in Power BI Desktop

1. Open Power BI Desktop and connect with the PostgreSQL database connector
   to `localhost:5432`, database `earthquake_analytics_test`, using locally
   configured credentials (never save passwords in the project).
2. Prefer Import mode and load the warehouse dimensions and both facts listed
   in `docs/powerbi_dashboard_guide.md`; create its one-to-many,
   single-direction relationships. Do not relate the facts to each other.
3. Add the documented DAX measures and build the Overview, Time and Regional
   Activity, and Magnitude/Depth/Event Type pages using the field/visual
   specifications in that guide.
4. Run `sql/41_validate_olap.sql`, refresh the Power BI model, and compare
   page totals to the guide's SQL-verified counts. Confirm year → month → day
   drill-down and region/year filtering.
5. Save the `.pbix` in the desired local project/output location and record
   the Power BI refresh time and checklist outcome. Power BI Desktop use,
   connector behavior, and the final dashboard remain manual and unverified
   by this repository task.

## Docker: PostgreSQL batch warehouse

### Prerequisites

- Docker Desktop installed and running.
- Docker Compose v2 available (`docker compose version`).
- The cleaned dataset at `data/processed/usgs_earthquakes_cleaned.csv`.
- The project SQL scripts and Docker batch-loader files.

### Configuration

The default Docker Compose service is:

- `postgres-dw`: PostgreSQL 18 database.

The one-off `batch-loader` is isolated in the `batch` profile. It creates the
warehouse, loads data, validates results, and exports OLAP summaries only when
explicitly invoked.

The Docker database uses host port `5434`, leaving a native PostgreSQL installation on port `5432` unaffected.

The database volume is named `earthquake_pg_dw_data`. It preserves database files when containers are stopped or recreated.

Keep credentials in the local `.env` file. Replace the password placeholders
before first use. Never commit `.env` or real passwords to GitHub.

### Start the Docker database

Run from the project root:

```powershell
docker compose config --quiet
docker compose up -d postgres-dw
docker compose ps
```

Wait until `postgres-dw` reports `Up (healthy)`.

### Run the batch ETL pipeline

```powershell
docker compose --profile batch run --rm batch-loader
```

The loader performs these stages:

1. Waits for PostgreSQL readiness and checks the target database.
2. Creates schemas, audit tables, staging tables, dimensions, facts, constraints, and indexes.
3. Verifies the cleaned CSV and its SHA-256 checksum.
4. Creates an audit batch and loads CSV records into staging.
5. Loads dimensions and fact tables.
6. Runs warehouse reconciliation checks.
7. Exports OLAP datasets and compares them with the existing reference exports.

A successful run ends with:

`=== Batch Loader & Validation Completed Successfully ===`

The loader log is saved under `logs/batch-loader/`.

### Verify the warehouse

Check the main row counts:

```powershell
docker compose exec -T postgres-dw psql -X -P pager=off -U postgres -d earthquake_analytics_test -c "SELECT 'fact_seismic_event' AS table_name, COUNT(*) AS row_count FROM earthquake_dw.fact_seismic_event UNION ALL SELECT 'fact_region_daily_seismicity', COUNT(*) FROM earthquake_dw.fact_region_daily_seismicity UNION ALL SELECT 'stg_usgs_event', COUNT(*) FROM earthquake_stage.stg_usgs_event;"
```

For the verified project snapshot, expected counts are:

- Event fact: 14,957 rows.
- Region-daily fact: 1,709 rows.
- Staging table: 14,957 rows.

Check ETL audit history:

```powershell
docker compose exec -T postgres-dw psql -X -P pager=off -U postgres -d earthquake_analytics_test -c "SELECT batch_id, source_file, expected_row_count, staged_row_count, inserted_event_count, updated_event_count, status, started_at, completed_at, error_message FROM earthquake_dw.etl_batch_audit ORDER BY batch_id DESC LIMIT 5;"
```

A successfully completed batch should have status `succeeded`.

### Connect to the Docker database

Use these settings in a PostgreSQL client:

- Host: `localhost`
- Port: `5434`
- Database: `earthquake_analytics_test`
- Username: `postgres`
- Password: the local `PGPASSWORD` value in `.env`

The existing native PostgreSQL database remains on port `5432`. Use the appropriate connection for each environment.

### Stop and restart

Stop the Docker services without deleting their persistent data:

```powershell
docker compose stop
```

Restart the PostgreSQL service:

```powershell
docker compose up -d postgres-dw
docker compose ps
```

To run the batch loader again:

```powershell
docker compose --profile batch run --rm batch-loader
```

**Important:** Do not use `docker compose down -v` for routine stopping or cleanup. The `-v` option removes named volumes and can delete the Docker warehouse data.

## Docker: distributed Spark and streaming

These are opt-in local demonstrations, separate from the validated batch
warehouse. Use Docker Desktop in Linux-container mode. Keep the existing
`earthquake_pg_dw_data` volume and native PostgreSQL service intact. If a local
`.env` does not exist, copy `.env.example` to `.env` and replace both
password placeholders with local secrets. Do not overwrite an existing `.env`.
Check Compose syntax without displaying expanded configuration:

```powershell
docker compose config --quiet
```

### Distributed batch with Spark

Run the Spark batch job from the project root:

```powershell
docker compose --profile distributed run --use-aliases --build --rm spark-batch
```

Compose starts only the Spark master and worker dependencies for this command;
it does not run the batch loader. The job reads the existing
`data/processed/usgs_earthquakes_cleaned.csv` and the read-only annual and
region-daily OLAP reference exports. It checks unique IDs and required fields,
reconciles aggregates against both references, writes yearly, monthly-region,
and region-daily Parquet output, and reads those output datasets back to
verify row counts. Results live in the separate named volume
`earthquake_spark_lakehouse_data`; the source CSV, SQL warehouse, and reports
are not overwritten.

Successful logs include `Annual summary parity PASS`,
`Region-daily summary parity PASS`, and `Parquet read-back PASS` records.
Stop the Spark services without deleting their data:

```powershell
docker compose --profile distributed stop spark-worker spark-master
```

### Kafka and Spark Structured Streaming

The streaming database and its `earthquake_stream` volume are separate from
the batch PostgreSQL service. Kafka is a one-node local KRaft broker. Start
only the broker, streaming database, Spark cluster, and consumer:

```powershell
docker compose --profile streaming up -d --build kafka postgres-streaming spark-master spark-worker
docker compose --profile streaming up -d spark-streaming
```

Send a clearly labelled, one-off synthetic test event (choose a new ID each
time):

```powershell
$eventId = "SYNTHETIC-DEMO-$([DateTime]::UtcNow.ToString('yyyyMMddTHHmmssZ'))"
docker compose --profile streaming run --rm usgs-producer --mode synthetic --event-id $eventId
```

Verify the isolated sink. The `is_synthetic` column distinguishes this
demonstration event from USGS observations:

```powershell
docker compose --profile streaming exec -T postgres-streaming sh -c 'psql -X -P pager=off -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT event_id, magnitude, source, is_synthetic FROM streaming.earthquake_events_live ORDER BY ingested_at_utc DESC LIMIT 10;"'
```

To demonstrate a newer synthetic catalog revision, send the same clearly
labelled ID with a later update timestamp:

```powershell
$eventId = "SYNTHETIC-DEMO-REVISION-TEST"
$baseTime = [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()
$revisionTime = $baseTime + 1000
docker compose --profile streaming run --rm usgs-producer --mode synthetic --event-id $eventId --updated-time-ms $baseTime
docker compose --profile streaming run --rm usgs-producer --mode synthetic --event-id $eventId --updated-time-ms $revisionTime
```

The streaming sink should still contain one row for that event ID, with the
later `source_updated_at_utc`. This uses a synthetic record only.

For a one-shot check of the actual USGS feed (without leaving a poller
running):

```powershell
docker compose --profile streaming run --rm usgs-producer --mode live --once
```

Start the live producer only when a live USGS feed is desired:

```powershell
docker compose --profile streaming up -d usgs-producer
docker compose --profile streaming logs -f usgs-producer spark-streaming
```

By default, the producer polls the USGS 4.5+ day GeoJSON feed every 60
seconds. It stores the most recently acknowledged update per event ID in a
separate SQLite volume; Spark uses persistent checkpoints and a PostgreSQL
upsert to tolerate replay and revised event IDs. Invalid messages are written
to a separate Parquet dead-letter path. The stream sink is not a forecast,
alert, or replacement for the historical batch archive. The single Kafka
broker has no high availability.

Stop only the opt-in services you started:

```powershell
docker compose --profile streaming stop spark-streaming usgs-producer kafka postgres-streaming spark-worker spark-master
```

All named volumes are retained by `stop`. Do not use `docker compose down -v`.
The Apache Spark image, Kafka image, and connector versions are pinned in
`docker-compose.yml`. Citus is not included: the published Citus Docker image
tags inspected for this project do not include PostgreSQL 18, and the existing
warehouse must not be downgraded or replaced.

### Focused local tests

The producer validation uses only Python's standard library and does not
import the dashboard's native numerical packages:

```powershell
.\.venv-dashboard\Scripts\python.exe -m unittest discover -s tests -v
```
