# Docker & Three-Architecture Warehouse Current State Audit

**Audit date:** 2026-11-29  
**Workspace:** `c:\Users\Nachiket\OneDrive\เอกสาร\projects\Earthquake-Analytics`  
**Audit rule:** Read-only inspection; no existing project files, databases, models, or virtual environments were modified.

---

## 1. Executive Summary

The repository currently implements **Architecture A (Traditional Batch Data Warehouse)** on native Windows tooling plus a local **Streamlit demonstration dashboard** (validated in `.venv-dashboard` on PSF-signed Python 3.13.15). **Architecture B (Distributed Batch)** and **Architecture C (Real-Time Streaming)** exist only as SVG diagrams and qualitative design documentation (`docs/architecture_evaluation.md`, `diagrams/part_j_*.svg`); zero Dockerfiles, Compose definitions, Spark jobs, Kafka producers/consumers, ClickHouse schemas, or Grafana configurations exist in the repository.

---

## 2. Detailed Inspection Findings

### 2.1 Existing Docker Files and Host Container Tooling
- **Repository files:** None. No `Dockerfile`, `docker-compose.yml`, `compose.yaml`, `.dockerignore`, or container config directories exist.
- **Host CLI availability (inspected):**
  - `docker.exe` version `29.7.2` (build `a7dcaa6`) and `docker-compose.exe` (`Docker Compose version v5.5.1`) are installed under `C:\Users\Nachiket\AppData\Local\Programs\DockerDesktop\resources\bin\`.
  - In the sandboxed shell, `docker compose` (CLI plugin subcommand) returned `unknown command: docker compose`, `docker info` hit `Access is denied` reading `C:\Users\Nachiket\.docker\config.json`, and the Docker Engine pipe `//./pipe/docker_engine` was unreachable (`The system cannot find the file specified`). Docker Desktop must be started and container builds/runs must be executed outside the restricted pipe/filesystem sandbox.

### 2.2 Existing PostgreSQL Batch Warehouse
- **Native host installation:** `psql (PostgreSQL) 18.6` exists at `C:\Program Files\PostgreSQL\18\bin\psql.exe`.
- **Live connectivity during this audit:** `pg_isready -h localhost -p 5432` returned `no response` and `Test-NetConnection 127.0.0.1:5432` returned `TcpTestSucceeded: False` from inside the sandbox (and `Get-Service` failed due to Service Control Manager privileges). Native PostgreSQL was therefore neither queried nor altered.
- **Documented validated state (`sql/README.md`, `sql/OLAP_README.md`, `docs/architecture_evaluation.md`):**
  - Database `earthquake_analytics_test` on PostgreSQL 18.6 (`localhost:5432`) holds Batch 1 (`succeeded`).
  - `earthquake_dw.fact_seismic_event`: **14,957** rows (14,957 unique `usgs_event_id` values; UTC `2024-01-01`–`2025-12-31`; magnitude `4.5`–`8.8`; year split `2024=6,397`, `2025=8,560`).
  - `earthquake_dw.fact_region_daily_seismicity`: **1,709** sparse Region × UTC Date rows (daily `event_count` sum = `14,957`, 0 aggregate mismatches, 0 unresolved required dimension keys).
  - Pre-exported OLAP results exist in `reports/olap_exports/*.csv` (10 CSVs) and `reports/earthquake_olap_results.pdf`.

### 2.3 Existing SQL Schema, Fact, and Dimension Tables (`sql/`)
17 SQL scripts + 2 READMEs are present and intact:
- **Schemas (`00_create_schemas.sql`):** `earthquake_dw`, `earthquake_stage`.
- **Audit & lineage (`01_create_audit_tables.sql`):** `earthquake_dw.etl_batch_audit`, `earthquake_dw.event_change_history`.
- **Staging (`02_create_staging_tables.sql`):** `earthquake_stage.stg_usgs_event` (all 33 cleaned CSV columns as `TEXT`, plus `stage_row_id` and `batch_id`).
- **9 Conformed dimensions (`03_create_dimensions.sql`):**
  - `dim_date`, `dim_time`, `dim_region`, `dim_location`, `dim_magnitude_band`, `dim_depth_band`, `dim_magnitude_type`, `dim_event_type`, `dim_catalog_source` (role-played as network, location source, and magnitude source).
- **2 Fact tables — Fact Constellation / Galaxy Schema (`04_create_fact_tables.sql`):**
  - `earthquake_dw.fact_seismic_event` (1 current row per `usgs_event_id`, 11 FK columns, exact `NUMERIC` scales matching observed CSV precision, `source_row_hash` MD5 check).
  - `earthquake_dw.fact_region_daily_seismicity` (sparse Region × UTC Date aggregate with additive `magnitude_sum`, `depth_sum_km`, and valid-value counts).
- **Constraints & indexes (`05_add_constraints_and_indexes.sql`):** 14 `ON DELETE RESTRICT` foreign keys and 11 B-tree indexes.
- **Load, validation, OLAP, and views:** `10_load_date_time_dimensions.sql`, `11_load_source_dimensions.sql`, `12_load_location_region_dimensions.sql`, `19_validate_staging.sql`, `20_load_fact_seismic_event.sql`, `21_refresh_fact_region_daily_seismicity.sql`, `30_reconciliation_checks.sql`, `40_olap_analytics.sql`, `41_validate_olap.sql`, `42_export_powerbi.sql`, `90_optional_views.sql` (`vw_region_daily_seismicity`, `vw_seismic_event`).

### 2.4 Existing Spark-Related Files
- **Repository:** None. Zero `.py`, `.scala`, `.jar`, or config files for Spark or PySpark exist.
- **Host:** `java` is not installed/on `PATH`, and `pyspark` is not installed in `.venv` or `.venv-dashboard`. Spark must run inside Linux Docker images containing a compatible JDK.

### 2.5 Existing Streaming-Related Files
- **Repository:** The `streaming/` directory exists at the project root and contains **0 files**.
- No event producer, consumer, schema registry, dead-letter topic logic, or checkpoint storage exists.

### 2.6 Existing Kafka, ClickHouse, and Grafana Configurations
- **Repository:** None. Zero files or configs exist for Kafka (KRaft/ZooKeeper), ClickHouse (DDL/configs), or Grafana (datasources, dashboards, provisioning).
- **Design reference:** Only documented conceptually in `diagrams/part_j_distributed_architecture.svg` (Partitioned ingest → Apache Spark → Object storage Parquet + ClickHouse serving + PostgreSQL → Distributed OLAP → Grafana/Power BI) and `diagrams/part_j_streaming_architecture.svg` (USGS ComCat live + batch → Apache Kafka → Spark Structured Streaming → ClickHouse recent analytics + PostgreSQL warehouse history + raw archive → Monitor/alert → Grafana/BI).

### 2.7 Newly Created Streamlit Dashboard (`dashboard/`)
- **Files present:**
  - `dashboard/app.py`, `dashboard/__init__.py`
  - `dashboard/components/chrome.py`, `dashboard/components/__init__.py`
  - `dashboard/utils/data.py`, `dashboard/utils/database.py`, `dashboard/utils/__init__.py`
  - **8 page modules** in `dashboard/pages/`: `project_overview.py`, `warehouse_architecture.py`, `data_mining.py`, `decision_tree.py`, `regression_analysis.py`, `exploratory_analysis.py`, `database_olap.py`, `project_viva.py`
  - Supporting files: `.streamlit/config.toml` (`address = "127.0.0.1"`), `.env.example`, `requirements-dashboard.txt`, `docs/PROJECT_DEMONSTRATION_DASHBOARD_GUIDE.md`, `reports/dashboard_implementation_audit.md`, `reports/dashboard_runtime_validation.md`.
- **Important observations:**
  - **Navigation vs. files on disk:** `dashboard/pages/database_olap.py` and `dashboard/utils/database.py` exist on disk, **but `dashboard/app.py` currently registers only 7 pages** (`database_olap` is omitted from imports and `pages` list in `dashboard/app.py`, matching the note in `reports/dashboard_runtime_validation.md` lines 10–11 and `docs/PROJECT_DEMONSTRATION_DASHBOARD_GUIDE.md` lines 48–63).
  - **Database connector behavior:** `dashboard/utils/database.py` uses `SQLAlchemy` + `psycopg` (`postgresql+psycopg`), reads `.env` (`DATABASE_URL` or `PGHOST`/`PGPORT`/`PGDATABASE`/`PGUSER`/`PGPASSWORD`), sets `-c default_transaction_read_only=on`, runs `SET TRANSACTION READ ONLY`, and `database_olap.py` enforces `EXPECTED_DATABASE = "earthquake_analytics_test"`.
  - **No `.env` file** exists yet at the root (`.env` is in `.gitignore`).
  - `warehouse_architecture.py` and `project_viva.py` explicitly report Distributed (B) and Streaming (C) as "Proposed / pending".

### 2.8 Existing Python Environments and Requirements
- **`.venv/` (Python 3.14.7):** Original analysis environment (`pandas 3.1.0`, `numpy 2.5.4`, `scikit-learn 1.9.1`, `mlxtend 0.25.0`, `matplotlib 3.11.2`, `seaborn 0.13.2`, `jupyterlab`). Native NumPy/Pandas imports are blocked on this Windows host by Code Integrity policy on unsigned `.cp314-win_amd64.pyd` extensions. Lacks `streamlit`, `plotly`, `pyspark`, `psycopg`, `clickhouse-connect`, `confluent-kafka`/`kafka-python`.
- **`.venv-dashboard/` (Python 3.13.15, PSF-signed):** Validated dashboard environment (`streamlit 1.67.0`, `pandas 3.1.1`, `numpy 2.5.5`, `plotly 6.9.0`, `scikit-learn 1.9.1`, `joblib 1.6.0`, `SQLAlchemy 2.1.9`, `psycopg 3.3.9` + `psycopg-binary`, `python-dotenv 1.2.4`, `pyarrow 26.0.1`). Must be preserved untouched.
- **Manifests:** Only `requirements-dashboard.txt` exists; no root `requirements.txt` or `pyproject.toml` exists for ETL/Spark/streaming containers.
- **Model artifact:** `models/decision_tree/magnitude_band_decision_tree.joblib` requires `scikit-learn==1.9.1` (verified in `models/decision_tree/model_metadata.json`).

---

## 3. Summary Matrix: Exists vs. Missing vs. Needs Modification

### What Already Exists (Preserve Untouched)
- Raw & cleaned datasets: `data/raw/usgs_earthquakes_2024_2025_m4_5.csv` (14,957 rows, 22 cols), `.metadata.json`, `data/processed/usgs_earthquakes_cleaned.csv` (14,957 rows, 33 cols).
- Analysis scripts & outputs: `src/` scripts, `models/decision_tree/`, `reports/` (data quality, regression, Apriori, decision tree, 10 OLAP CSVs, PDF).
- Native PostgreSQL 18.6 batch warehouse (`earthquake_analytics_test`) and `sql/*.sql` batch DDL/ETL/OLAP scripts.
- Validated `.venv-dashboard/` (Python 3.13.15) and existing `dashboard/` pages/components.
- `diagrams/part_j_*.svg` and `docs/architecture_evaluation.md`.

### What Is Missing
1. **Docker infrastructure:** `docker-compose.yml`, service `Dockerfile`s, `.dockerignore`, initialization entrypoints, healthchecks, named volumes, and container network.
2. **Containerized Batch Warehouse (Arch A):** Docker PostgreSQL 18 service initialized safely with `sql/00..05`, automated repeatable loader (`psql` runner or Python/psql container) that stages `usgs_earthquakes_cleaned.csv`, loads dimensions/facts, runs `30_reconciliation_checks.sql` and `41_validate_olap.sql`, and keeps host port isolated from native PostgreSQL `5432`.
3. **Distributed Batch Warehouse (Arch B):**
   - Object storage / Parquet lake layer (e.g., MinIO S3-compatible or shared lake volume with partitioned Parquet bronze/silver/gold datasets).
   - Spark cluster (Spark Master + Worker(s)) and PySpark distributed batch ETL job (`spark/` or `src/spark/`) reading the USGS catalog / raw CSV, applying Phase 2 cleaning & partitioning (`year`/`month`/`region`), writing Parquet lakehouse tables, and loading ClickHouse / PostgreSQL serving tables.
   - ClickHouse analytical warehouse (DDL for event-level `MergeTree`/`ReplacingMergeTree` and daily region aggregates + reconciliation queries).
4. **Real-Time Streaming Warehouse (Arch C):**
   - Apache Kafka broker (KRaft single-node mode — avoids extra ZooKeeper container overhead) + topic provisioning (`usgs.earthquakes.raw`, optional `usgs.earthquakes.dlq`).
   - USGS Kafka producer (`streaming/producer.py`) supporting both live USGS FDSN polling (near-real-time feed) and deterministic catalog replay mode (for reproducible demos/benchmarks without external network dependency).
   - Spark Structured Streaming job (`streaming/spark_stream_processor.py`) with checkpointing, schema validation, deduplication/revision handling by `usgs_event_id`, event-time watermarked windows, and dual/micro-batch sinks to ClickHouse (hot analytics) and PostgreSQL or Parquet archive.
5. **Observability & BI Serving:**
   - Grafana service with provisioned datasources (ClickHouse + PostgreSQL) and pre-built JSON dashboards covering batch warehouse KPIs, distributed aggregates, and streaming freshness/lag/throughput metrics.
6. **Containerized Dashboard & Optional Integration:**
   - Optional containerized Streamlit service (using Python 3.13 + `requirements-dashboard.txt`) or `.env` pointing host `.venv-dashboard` to Docker PostgreSQL on mapped port `5433`, plus additive (non-destructive) live-architecture status / ClickHouse & streaming observability views if desired later.

### What Needs Careful Modification (Minimal, Additive, Non-Breaking)
- **Existing `sql/*.sql`:** Should **not** be altered in place so native PostgreSQL reproducibility remains 100% intact. Instead:
  - Container init/loader wrappers can mount `sql/` read-only and handle Linux path normalization (e.g., `sql/42_export_powerbi.sql` uses Windows backslashes `reports\olap_exports\...` in `\copy`, which should be adapted via a Linux-safe wrapper or dedicated container export script rather than breaking Windows `sql/42_export_powerbi.sql`).
  - `40_olap_analytics.sql` and `41_validate_olap.sql` enforce `current_database() = 'earthquake_analytics_test'`, so the Docker PostgreSQL service **should create and use `POSTGRES_DB=earthquake_analytics_test`** to stay 100% compatible with existing SQL guards.
- **Dashboard (`dashboard/app.py` and `dashboard/utils/database.py`):**
  - Keep existing 7 pages and `.venv-dashboard` runtime untouched during Docker infrastructure setup.
  - Note: `dashboard/pages/database_olap.py` already exists on disk; re-enabling it in `dashboard/app.py` (or adding an additive Docker/ClickHouse/Streaming status page) should be an explicit, separate step after the Docker PostgreSQL service is validated, and `.streamlit/config.toml` should remain `127.0.0.1` for local Windows runs while a Docker Streamlit CMD overrides `--server.address 0.0.0.0`.

---

## 4. Potential Compatibility Issues & Risks

1. **Port Collision with Native PostgreSQL (`5432`):**
   - Native PostgreSQL 18.6 uses `localhost:5432`.
   - **Mitigation:** Expose Docker PostgreSQL on host port **`5433:5432`** (internal container network stays `postgres:5432`), and use a dedicated Docker volume (`pg_dw_data`). Never mount native PostgreSQL's Windows data directory into Docker.
2. **Windows Docker CLI / Sandbox Constraints:**
   - `docker compose` plugin failed with `unknown command` while `docker-compose.exe` (`v5.5.1`) is available; `.docker/config.json` and `//./pipe/docker_engine` were blocked inside the sandbox.
   - **Mitigation:** Ensure Docker Desktop is running; verify both `docker-compose` and `docker compose` outside the sandbox (`BypassSandbox: true` when executing Docker commands), and keep Compose files compatible with Compose Specification (`v3.8+` / Compose v5).
3. **`sql/` Client Meta-Commands & Windows Path Separators:**
   - `sql/20_load_fact_seismic_event.sql` uses `psql`-specific `\ir` and `:batch_id`, and `sql/README.md` uses `\copy ... FROM 'data/processed/usgs_earthquakes_cleaned.csv'`. `sql/42_export_powerbi.sql` uses `reports\olap_exports\...` (backslashes fail as directory paths on Linux containers).
   - **Mitigation:** Run batch loading inside a PostgreSQL-client/loader container using `psql` from the mounted project root, and keep Linux-path export scripts separate from Windows `sql/42_export_powerbi.sql`.
4. **Numeric Precision & Hash Parity Across Spark / ClickHouse / PostgreSQL:**
   - PostgreSQL `fact_seismic_event` uses high-scale exact decimals (`NUMERIC(14,13)` for `mag`, `NUMERIC(15,12)` for `depth_km`, etc.) and `md5((to_jsonb(s) - 'stage_row_id' - 'batch_id')::TEXT)` for `source_row_hash`.
   - Floating-point `DOUBLE`/`Float64` in Spark or ClickHouse can introduce rounding differences vs. PostgreSQL `NUMERIC`.
   - **Mitigation:** Cast/preserve `Decimal` types in Spark (`DecimalType`) and ClickHouse (`Decimal` / `Float64` documented explicitly) when reconciling row counts, sums, and min/max values against PostgreSQL.
5. **Spark + Kafka Connector & Scala/Spark Version Alignment:**
   - Spark Structured Streaming requires exact Scala binary version alignment for `spark-sql-kafka-0-10` and JDBC/ClickHouse connectors (e.g., Spark `3.5.x` with Scala `2.12` and matching `org.apache.spark:spark-sql-kafka-0-10_2.12:3.5.x` + PostgreSQL JDBC driver).
   - **Mitigation:** Pin exact Spark image tags (`3.5.x`), pre-bake or cache connector JARs in a custom Spark `Dockerfile` so startup does not fail offline or stall on Maven downloads every run.
6. **Memory / CPU Footprint on Local Windows Docker Desktop:**
   - Running PostgreSQL + MinIO + Spark (Master + Worker) + Kafka + ClickHouse + Grafana + Streamlit simultaneously can easily exceed 8–12 GB RAM if JVM heaps are uncapped.
   - **Mitigation:** Use KRaft mode for Kafka (no ZooKeeper), single Spark Worker with bounded memory (`1g`–`2g`), ClickHouse memory limits, and Docker Compose **profiles** (`batch`, `distributed`, `streaming`, `full`) so architectures can run independently or together.
7. **Python & Scikit-Learn Version Parity for Dashboard Container:**
   - `models/decision_tree/magnitude_band_decision_tree.joblib` was serialized with `scikit-learn==1.9.1` on Python `3.13.15`.
   - **Mitigation:** If containerizing Streamlit, use `python:3.13-slim` and `requirements-dashboard.txt` (`scikit-learn==1.9.1`) so the existing `.joblib` model loads without version warnings or unpickling errors.
8. **USGS Live API Network Dependency for Streaming:**
   - External network outages or slow USGS polling intervals (real M≥4.5 earthquakes occur roughly ~20 times/day globally) would leave a live-only demo idle.
   - **Mitigation:** Implement dual-mode Kafka producer: `replay` mode (streams historical 2024–2025 catalog events at configurable rate for deterministic testing/demo) and `live` mode (polls USGS FDSN ComCat geojson/csv feed incrementally).

---

## 5. Proposed Docker Service Architecture

Using Docker Compose profiles on a shared bridge network (`earthquake_net`), preserving native Windows PostgreSQL (`5432`) and `.venv-dashboard/`:

```text
                        ┌─────────────────────────────────────────────┐
                        │         Shared Docker Network               │
                        │            (earthquake_net)                 │
                        └─────────────────────────────────────────────┘

[Arch A: Batch Warehouse]
  usgs_cleaned.csv ──► batch-loader (psql/python) ──► postgres-dw (PG 18, host :5433)
                                                           │
[Arch B: Distributed Batch]                                ▼
  raw/cleaned CSV ──► minio (S3 object store :9000/:9001)  │
                         │                                 │
                         ▼                                 │
                   spark-master / spark-worker ────────────┼──► clickhouse (:8123/:9000->8124/9004)
                   (PySpark batch ETL -> Parquet + CH/PG)  │           │
                                                           │           │
[Arch C: Real-Time Streaming]                              │           │
  USGS API / Replay ──► kafka-producer ──► kafka (KRaft :9092)         │
                                               │                       │
                                               ▼                       ▼
                                     spark-streaming ────────► clickhouse + postgres-dw
                                                                       │
[Visualization & BI]                                                   ▼
  grafana (:3000) ◄── provisioned ClickHouse & Postgres-DW datasources
  streamlit-app (:8502 -> :8501) OR host .venv-dashboard (:8501) ──► postgres-dw (:5433)
```

### Planned Container Inventory & Port Mapping (Conflict-Free with Host)
| Service | Image / Base | Purpose | Host Port | Profile |
|---|---|---|---|---|
| `postgres-dw` | `postgres:18` | Containerized batch/archive DW (`earthquake_analytics_test`) | `5433:5432` | `batch`, `distributed`, `streaming` |
| `batch-loader` | `postgres:18` / Python | Idempotent staging, DDL/load & OLAP validation runner | — | `batch` |
| `minio` | `minio/minio` | S3-compatible object storage for Parquet lakehouse | `9000`, `9001` | `distributed` |
| `spark-master` | Custom Spark 3.5 + JDK + JARs | Spark cluster master + UI | `8080`, `7077` | `distributed`, `streaming` |
| `spark-worker` | Custom Spark 3.5 + JDK + JARs | Bounded-memory Spark executor | `8081` | `distributed`, `streaming` |
| `clickhouse` | `clickhouse/clickhouse-server` | Columnar OLAP & real-time serving warehouse | `8123`, `9004:9000` | `distributed`, `streaming` |
| `kafka` | `apache/kafka` (KRaft) | Event streaming broker (no ZooKeeper) | `9092` | `streaming` |
| `kafka-producer` | Custom `python:3.13-slim` | USGS replay + live FDSN event producer | — | `streaming` |
| `spark-streaming` | Custom Spark 3.5 | Structured Streaming consumer + checkpointing | `4040` | `streaming` |
| `grafana` | `grafana/grafana` | Live streaming & warehouse operational dashboards | `3000` | `distributed`, `streaming` |
| `dashboard` | Custom `python:3.13-slim` | Optional containerized Streamlit (`--server.address 0.0.0.0`) | `8502:8501` | `dashboard` |

---

## 6. Phased Implementation Plan & Estimated Order

### Phase 0: Environment & Docker Readiness Check
1. Verify Docker Desktop daemon is running and test `docker info` + `docker compose` / `docker-compose` outside sandbox.
2. Create `.dockerignore` and environment template additions (keeping `.env` untracked).

### Phase 1: Containerized Batch Warehouse (Architecture A)
1. Build `docker-compose.yml` foundation (`earthquake_net`, `postgres-dw` on `5433:5432` with `POSTGRES_DB=earthquake_analytics_test` and isolated volume).
2. Add `docker/postgres/init/` and an idempotent `batch-loader` script that runs `sql/00..05`, stages `data/processed/usgs_earthquakes_cleaned.csv`, runs `sql/10..12`, `20_load_fact_seismic_event.sql` (including `21_refresh_fact_region_daily_seismicity.sql`), `30_reconciliation_checks.sql`, `90_optional_views.sql`, and `41_validate_olap.sql`.
3. **Validation gate:** Confirm 14,957 event rows, 1,709 daily rows, `batch_id=1` `succeeded`, `41_validate_olap.sql` PASS, and native PostgreSQL on `5432` completely untouched.

### Phase 2: Distributed Batch Warehouse (Architecture B — Spark + Parquet/MinIO + ClickHouse)
1. Add `minio`, `spark-master`, `spark-worker` (custom Spark image with PostgreSQL JDBC, Hadoop AWS/S3A, and ClickHouse connectors pre-installed), and `clickhouse` (with schema init SQL for `earthquake_olap.fact_seismic_event` and `earthquake_olap.fact_region_daily_seismicity`).
2. Implement PySpark distributed batch ETL (`spark/batch_etl.py`): reads raw/cleaned catalog, partitions by `year`/`month`/`region_group`, writes Bronze/Silver/Gold Parquet to MinIO (`s3a://earthquake-lake/...`), computes regional/band aggregates, and loads ClickHouse serving tables.
3. Implement Spark-to-PostgreSQL reconciliation check (`spark/reconcile_batch.py`) comparing row counts, year splits (`6,397` / `8,560`), magnitude bounds (`4.5`–`8.8`), and daily regional totals against the PostgreSQL batch truth.
4. **Validation gate:** Parquet lake populated in MinIO, ClickHouse OLAP queries return exact matching totals (14,957 events / 1,709 daily groups).

### Phase 3: Real-Time Streaming Warehouse (Architecture C — Kafka + Spark Structured Streaming + ClickHouse + PostgreSQL)
1. Add `kafka` (KRaft mode) with automatic topic creation (`usgs.earthquakes.raw`, `usgs.earthquakes.dlq`).
2. Implement `streaming/producer.py`:
   - `replay` mode: streams records from the catalog with configurable rate/batch size and synthetic or original timestamps for repeatable testing.
   - `live` mode: polls USGS FDSN Event API incrementally (`updatedafter`) and publishes JSON events keyed by `usgs_event_id`.
3. Implement `streaming/spark_stream_processor.py`:
   - Reads Kafka topic, validates schema (routes malformed payloads to DLQ), applies Phase 2 derivations (`MagnitudeBand`, `DepthBand`, `RegionGroup`, `DayNightBand`), deduplicates/handles revisions via watermark/state or ClickHouse `ReplacingMergeTree`, tracks ingestion/processing timestamps for freshness/lag metrics, and writes micro-batches to ClickHouse (`earthquake_stream.events_live` and windowed aggregates) + optional PostgreSQL audit/archive table.
4. **Validation gate:** End-to-end replay test confirms messages flow USGS Producer → Kafka → Spark Structured Streaming → ClickHouse with checkpoint recovery tested across container restart.

### Phase 4: Grafana Monitoring & Optional Dashboard Integration
1. Add `grafana` with provisioned ClickHouse & PostgreSQL datasources and JSON dashboards (`docker/grafana/provisioning/`):
   - Dashboard 1: Seismic Warehouse & OLAP Overview (PostgreSQL + ClickHouse).
   - Dashboard 2: Streaming Freshness, Lag, Throughput & Recent Events (ClickHouse).
2. Add optional `dashboard` container profile (Python 3.13 + `requirements-dashboard.txt`, `--server.address 0.0.0.0`, mapped `8502:8501`) and, only if requested, enable `database_olap` / add an additive live-stack status view in Streamlit without breaking the existing 7 validated pages or `.venv-dashboard/`.
3. **Validation gate:** Full `docker compose --profile full up`, Grafana panels load live data, Streamlit connects read-only to `postgres-dw`, and final verification report + README updates are produced.

---

## 7. Preservation Checklist

- Native Windows PostgreSQL (`localhost:5432`, `earthquake_analytics_test`): **Preserved untouched** (Docker PG isolated on `5433`).
- `.venv-dashboard/` (Python 3.13.15): **Preserved untouched**.
- `.venv/` (Python 3.14.7): **Preserved untouched**.
- Existing Streamlit dashboard (`dashboard/`): **Not rewritten** during audit or Docker setup.
- Existing `sql/*.sql`, `data/`, `models/`, `reports/` validated artifacts: **Preserved unmodified**.
