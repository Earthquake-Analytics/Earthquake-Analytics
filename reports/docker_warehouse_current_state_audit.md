# Docker and Warehouse Current-State Audit

**Audit date:** 2026-12-01

**Repository:** `nachiket-30/Earthquake-Analytics`, branch `main`

**Purpose:** Record the verified project state before adding distributed and streaming implementations.

## Executive summary

The batch warehouse is implemented and running in the existing Docker Compose
PostgreSQL 18 service. A read-only query on this audit date verified PostgreSQL
18.7, 14,957 rows in `earthquake_dw.fact_seismic_event`, and 1,709 rows in
`earthquake_dw.fact_region_daily_seismicity`. Its named volume is
`earthquake_pg_dw_data`; it must be preserved.

The repository contains no Spark jobs, Kafka producer/consumer, streaming
database, or Compose configuration for those components. The tracked
`streaming/` directory is empty. Existing project documentation calls these
architectures proposals. The separate Streamlit dashboard is implemented with
seven registered pages; its existing Power BI work remains separate.

The Docker Engine is available during this audit. However, the distributed
volumes named `02_distributed_dw_master_data`,
`02_distributed_dw_worker1_data`, and `02_distributed_dw_worker2_data` are
labelled as belonging to another Compose project (`02_distributed_dw`) and
have no matching configuration in this repository. Their contents were not
inspected or changed. They must not be treated as evidence that this
repository has a runnable distributed implementation.

## Audit evidence

- `docker compose config --quiet` succeeds for the existing Compose file.
- `docker compose ps` shows `postgres-dw` running and healthy on
  `127.0.0.1:5434 -> 5432`; the container uses image `postgres:18` and the
  existing `earthquake_pg_dw_data` volume mounted at `/var/lib/postgresql`.
- A read-only `psql` query inside that container reports database
  `earthquake_analytics_test`, PostgreSQL `18.7`, schemas `earthquake_dw` and
  `earthquake_stage`, 14,957 event-fact rows, and 1,709 regional-daily rows.
  No batch table or row was modified by this audit.
- The latest retained batch-loader log ends with successful reconciliation
  and OLAP export parity for all ten exports. This is historical loader
  evidence, not a new loader run.
- The worktree had one pre-existing untracked file:
  `logs/batch-loader/batch_loader_20261130T140955Z.log`. It was left intact.
- `docker-compose.yml` currently defines only `postgres-dw` and
  `batch-loader`. It maps host port 5434 and names the existing volume
  `earthquake_pg_dw_data`. Both services currently have the insecure local
  password fallback `earthquake_dw_local`; the tracked `.env.example` also
  uses that value and says Docker host port 5433. These configuration
  inconsistencies should be corrected without changing the existing
  database volume.
- Local environment settings are in `.env`; secret values were not read or
  reported. Host port 5432 is reserved by the native PostgreSQL setup; do not
  publish a new service there.
- The current source file is
  `data/processed/usgs_earthquakes_cleaned.csv` (33 columns, 14,957 rows,
  approximately 4.5 MB). Existing OLAP references include
  `reports/olap_exports/annual_trends.csv`,
  `monthly_trends.csv`, and `region_daily_counts.csv`.
- Spark 3.5.10's official Docker Hub tag
  `3.5.10-scala2.12-java17-python3-r-ubuntu` is published. Spark's 3.5.10
  documentation specifies connector artifact
  `org.apache.spark:spark-sql-kafka-0-10_2.12:3.5.10`; the Scala suffix and
  version must match the Spark image.
- A Docker Hub query for Citus `postgres_18` tags returned zero results.
  Published Citus tags observed during this audit include PostgreSQL 16 and
  17, not PostgreSQL 18. Citus therefore cannot be added to the existing
  PostgreSQL 18 service without changing its major version or using an
  unverified build. Neither is justified for this project.
- The project has `.venv` (Python 3.14.7) and `.venv-dashboard`
  (Python 3.13.15). No PySpark dependency, Java runtime, or Spark executable
  was found in the repository environments. Do not alter either environment.
- Dashboard source registers seven pages. The Dashboard Database & OLAP page
  is not registered, and its module remains on disk. A prior runtime report
  documents a successful validation snapshot, but the latest known Windows
  Application Control event blocked Pandas native extensions during a later
  launch; treat current dashboard runtime as environment-limited rather than
  newly verified.
- Existing architecture documentation accurately describes distributed
  processing and streaming as proposals. Existing warehouse DDL, ETL, facts,
  dimensions, and Power BI files are present and are outside the scope of
  modifications.

## Existing, partial, and missing components

| Area | Status | Evidence / boundary |
|---|---|---|
| PostgreSQL batch warehouse | **Implemented and running** | PostgreSQL 18.7, `earthquake_analytics_test`, `earthquake_dw` and `earthquake_stage`; live row counts verified read-only. |
| Batch ETL and OLAP | **Implemented** | Existing SQL scripts, Docker batch loader, ten comparison exports, and a retained successful loader log. |
| Batch Docker storage | **Implemented; preserve** | `earthquake_pg_dw_data`, mounted by `postgres-dw`; no migration or volume recreation is part of this phase. |
| Streamlit dashboard | **Implemented** | Separate dashboard with seven registered pages; it is not Power BI. Latest startup is constrained by a native-extension policy block. |
| Spark distributed pipeline | **Missing in repository** | No Spark source, image, job, or requirements. Out-of-repository volumes are not project implementation evidence. |
| Citus distribution | **Not compatible with current PG image** | No published Citus PostgreSQL 18 image tag was found; do not downgrade or replace PostgreSQL 18. |
| Kafka and live producer | **Missing** | No broker configuration, producer, topic, or source polling code. |
| Spark Structured Streaming | **Missing** | No consumer, checkpointing, or streaming sink. |
| Isolated streaming storage | **Missing** | No streaming database or tables. |
| ClickHouse / Grafana | **Missing** | No repository configuration; not required for the proposed isolated PostgreSQL streaming sink. |
| Tests and reproducible service checks | **Partial** | Existing batch evidence only; no tests for the distributed or streaming pipelines. |
| Documentation | **Partial** | Existing batch and dashboard guides; distributed and streaming are documented as proposals. |

## Compatibility and operational risks

1. **Protect the existing batch warehouse.** Keep
   `earthquake_pg_dw_data`, `postgres-dw`, port 5434, and all current batch
   tables. Do not run `docker compose down -v`, rebuild its volume, or execute
   the batch loader as a side effect of another profile.
2. **Use separate storage for streaming.** The proposed streaming PostgreSQL
   service must have its own database and named volume, no host port
   publication, and no dependency on or write access to batch facts.
3. **Do not force Citus into PostgreSQL 18.** The published Citus image tags
   do not include PG18. A separate PG17 cluster would not be a drop-in
   extension for the existing PG18 database and would add unverified
   migration/copy work.
4. **Pin compatible Spark artifacts.** Spark 3.5.10, Scala 2.12, Java 17,
   and `spark-sql-kafka-0-10_2.12:3.5.10` are a compatible version set.
   The connector must be resolved at runtime; image pull and execution still
   require Docker.
5. **Keep one-node Kafka settings explicit.** Local replication factor is
   one, not a production availability design. State producer deduplication,
   Kafka retention, stream checkpoints, restart/replay, and synthetic test
   records must be documented.
6. **Keep credentials local.** Remove Compose password fallbacks, use
   environment variables from ignored `.env`, update `.env.example` with
   replace-before-use placeholders, and never print expanded Compose
   configuration.
7. **Account for local resource limits.** Spark worker/driver and Kafka heap
   should be capped. Run the batch Spark job separately from the continuously
   running stream profile when memory is constrained.
8. **Separate historical proof from current validation.** The existing
   batch-loader log proves an earlier run only. New service tests must report
   their actual status and not infer success from image tags or configuration
   parsing.

## Proposed Docker service architecture

Preserve the current batch profile and add isolated opt-in profiles:

```text
existing batch:
  postgres-dw (PostgreSQL 18, existing volume, host port 5434)
  batch-loader (explicit one-shot invocation only)

distributed profile:
  spark-master -> spark-worker
  spark-batch -> reads the cleaned CSV and read-only OLAP reference CSVs
               -> writes partitioned Parquet summaries to a new named volume

streaming profile:
  postgres-streaming (PostgreSQL 18, separate database and named volume)
  kafka (single-node KRaft, persistent broker volume)
  usgs-producer -> Kafka topic (live USGS mode; labelled synthetic demo mode)
  spark-streaming -> Kafka -> Structured Streaming/checkpoint -> upsert into
                     the isolated streaming database
```

The streaming sink is deliberately not the validated historical warehouse.
ClickHouse and Grafana are not added in this implementation: PostgreSQL gives
the streaming path a queryable isolated sink without introducing another
database and dashboard to validate. No Citus service is added because the
current PG18 compatibility requirement cannot be met with a published image.

## Phased implementation plan

| Phase | Work | Validation gate |
|---|---|---|
| 0. Audit (complete) | Record repository and live batch state; identify compatibility and safety boundaries. | This report; read-only counts match 14,957 and 1,709. |
| 1. Safe Compose baseline | Keep the batch volume and port; make batch execution explicit; remove credential fallbacks; define isolated named volumes and profiles. | `docker compose config --quiet`; inspect Compose resource names and ensure no batch volume change. |
| 2. Distributed batch | Add a pinned Spark standalone master/worker and a job that reads the existing CSV, writes partitioned Parquet summaries, and compares selected aggregates with existing OLAP exports. | Unit checks for transformations; run Spark job and reconcile output counts/aggregates. |
| 3. Streaming ingestion | Add one-node Kafka, a USGS GeoJSON producer with persistent ID/update deduplication, and an explicitly labelled synthetic test mode. | Producer/parser/dedup unit tests; topic receives live or synthetic messages only when explicitly started. |
| 4. Structured Streaming and isolated sink | Add Spark Kafka connector, checkpointed consumer, invalid-message handling, and idempotent upsert into separate streaming PostgreSQL storage. | Restart/checkpoint test; duplicate/revision test; confirm no writes to batch tables. |
| 5. Documentation and assignment outputs | Update README and architecture status; add service runbooks, recovery/troubleshooting, and at least 30 student-friendly viva questions. | Follow each documented command; explicitly record any Docker test not run. |
| 6. End-to-end verification | Build and run the new profiles; inspect Parquet summaries and streaming rows; re-read batch fact counts. | All available tests pass and batch counts remain unchanged; otherwise report exact blocker and remaining test. |

The project implementation and documentation phases should be completed in
that order. Service execution is only reported as successful after it runs;
compatibility metadata and static configuration are not substitutes for
end-to-end testing.

## References

- [Apache Spark 3.5.10 Docker image tags](https://hub.docker.com/r/apache/spark/tags)
- [Spark 3.5.10 Structured Streaming + Kafka guide](https://spark.apache.org/docs/3.5.10/structured-streaming-kafka-integration.html)
- [Citus Docker image tags](https://hub.docker.com/r/citusdata/citus/tags)
- [Existing batch warehouse guide](../sql/README.md)
- [Existing architecture evaluation](../docs/architecture_evaluation.md)
- [Streamlit dashboard guide](../docs/PROJECT_DEMONSTRATION_DASHBOARD_GUIDE.md)

## Post-audit implementation and validation

**Status date:** 2026-12-01

The implementation phases following this baseline audit are now complete for
the local demonstration scope. The audit findings above describe the state
before implementation and are intentionally retained as historical evidence.

### Implemented and exercised

- Added opt-in `distributed` and `streaming` Compose profiles while preserving
  the existing `postgres-dw` service, `earthquake_pg_dw_data` volume, and
  published batch port. The stream sink, broker, producer state, Spark output,
  and Spark checkpoints use separate volumes.
- The Spark batch job read the existing cleaned CSV and OLAP reference files
  without modifying them. It validated **14,957 rows and unique event IDs**,
  passed annual and region-daily aggregate parity checks, and wrote/read back
  **2 yearly**, **96 monthly-region**, and **1,709 region-daily** Parquet
  groups.
- The one-shot USGS producer fetched **36 feed features** and published **36
  new revisions**. A repeat poll published **0 new revisions**, verifying
  persistent producer deduplication.
- Spark Structured Streaming consumed Kafka records and committed them to
  `earthquake_stream`, an isolated PostgreSQL 18 database. A synthetic
  revision integration check published two increasing update timestamps for
  the same event ID; the sink retained **one current row** with the later
  timestamp. Synthetic demonstration records are explicitly marked and are
  not USGS observations.
- Final read-only batch checks still report **14,957** event-fact rows with
  **14,957** unique IDs and **1,709** region-daily rows summing to **14,957**
  events. No batch warehouse table or row was written by the new pipelines.
- Python unit tests, Python compilation, Docker Compose configuration
  validation, and `git diff --check` passed. The streaming container logs
  showed committed microbatches for live and synthetic records.

### Remaining limitations

- These are single-machine, opt-in educational prototypes. They have no
  measured performance advantage, production availability, cost, or service
  level.
- ClickHouse, Citus, Grafana, stream dashboards/alerts, orchestration, and
  scheduled batch-to-stream reconciliation are not implemented. The existing
  Streamlit and Power BI dashboards remain separate.
- The Kafka producer's live-feed test was one-shot; continuous feed polling
  is available as an explicit service command but was not left running.
- Service images and named volumes are retained for reproducibility. The new
  demo services were not removed with `down -v`; the original batch database
  remains running and unchanged.

### Final state and evidence

The local prototypes, their exact run commands, and the final demonstration
flow are documented in the root `README.md` and
`docs/FINAL_PROJECT_DEMO_AND_VIVA.md`. The diagrams and
`docs/architecture_evaluation.md` distinguish implemented local functionality
from unimplemented production components. This addendum supplements rather
than replaces the pre-implementation inventory and safety boundaries above.
