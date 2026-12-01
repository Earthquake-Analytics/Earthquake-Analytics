# Part J — Architecture evaluation

## Executive decision

Retain the **existing PostgreSQL batch warehouse as the authoritative
historical system**. It remains the validated source for event-level and
daily-region analysis, OLAP exports, and modeling. Separate local Docker
prototypes now demonstrate distributed batch processing with Spark and event
ingestion through Kafka and Spark Structured Streaming. They are runnable
academic demonstrations, not replacements for the batch warehouse or
production-ready services.

The prototypes establish functional data flow and reconciliation, but no
distributed performance benchmark, production availability, cost, or
service-level objective has been measured. Keep them opt-in and separate.
Further operational investment is justified only by measured workload growth
or an explicit freshness requirement.

## Inspected project state

Evidence was inspected in the actual project files and the local test database:

- At the pre-implementation baseline, `streaming/` had no implementation
  artifacts and there were no distributed jobs. The current local prototypes
  and their verification are documented in the post-audit addendum in
  `reports/docker_warehouse_current_state_audit.md`. There is no separate
  formal assignment/rubric file in the project root or inspected
  documentation; this evaluation follows the Part J brief supplied by the
  user.
- The executed data path is a USGS FDSN ComCat historical CSV extraction,
  Phase 2 profiling/derived categories, PostgreSQL staging and dimensional
  loading, then OLAP SQL, CSV reports, and Python analyses.
- `earthquake_analytics_test` was checked using read-only queries at
  `localhost:5432` on PostgreSQL 18.6. It contains the `earthquake_dw`
  dimensions, audit/history tables, `fact_seismic_event`,
  `fact_region_daily_seismicity`, and two reporting views. The local
  `earthquake_stage` objects also remain part of the load design.
- Current verified facts are 14,957 event rows with 14,957 distinct USGS IDs,
  1,709 sparse Region × UTC Date rows, and a daily count sum of 14,957.
  Previously recorded SQL reconciliation found zero daily aggregate
  mismatches and zero unresolved required dimension keys.
- Ten OLAP CSV exports, regression results, Apriori outputs, and Decision Tree
  outputs exist. Power BI documentation and exports exist, but the guide says
  Desktop, connector, authentication, and `.pbix` build have not been tested.
- The pre-implementation audit found no Kafka, Spark, ClickHouse, Grafana,
  distributed execution engine, or live consumer/producer in the project
  tree; the current local prototypes are described in the post-audit evidence
  below.

### Database grain relevant to architecture

| Relation | Grain / purpose |
|---|---|
| `earthquake_dw.fact_seismic_event` | One current record per USGS event ID; event detail and measurements. |
| `earthquake_dw.fact_region_daily_seismicity` | One sparse row per observed Region × UTC Date; additive daily counts and sums. |
| `earthquake_dw.dim_date`, `dim_time`, `dim_region`, `dim_location`, `dim_magnitude_band`, `dim_depth_band`, `dim_magnitude_type`, `dim_event_type`, `dim_catalog_source` | Conformed descriptive dimensions; source dimension is used in three roles. |
| `earthquake_dw.etl_batch_audit`, `event_change_history` | Batch lineage/status and event revision history. |

The two facts must not be joined to each other for event counting. They serve
different grains; analytics uses each fact separately and shares conformed
dimensions.

## Architecture diagrams

All diagrams use the same source → ingestion → processing → storage →
analytics → visualization progression.

1. [Current batch architecture](../diagrams/part_j_batch_architecture.svg) —
   implemented path, with the current Power BI status marked accurately.
2. [Distributed batch architecture](../diagrams/part_j_distributed_architecture.svg) —
   a verified local Spark prototype that validates and aggregates the existing
   CSV, checks OLAP parity, and writes partitioned Parquet. ClickHouse and BI
   serving are not implemented.
3. [Streaming architecture](../diagrams/part_j_streaming_architecture.svg) —
   a verified local Kafka/Spark Structured Streaming prototype with a separate
   PostgreSQL sink. Grafana, production monitoring, and historical batch
   reconciliation are not implemented in this path.

## Measured evidence and comparison method

The following are observations, not estimates:

- Database: `earthquake_analytics_test`, PostgreSQL 18.6, localhost.
- Database size at measurement: **35 MB** (`pg_database_size`, rounded by
  `pg_size_pretty`); event fact total relation size **7,304 kB**; regional
  daily fact total relation size **504 kB**. These sizes are specific to this
  database snapshot and include PostgreSQL relation/index storage as returned
  by `pg_total_relation_size` for the facts.
- A read-only UTC annual aggregation over the 14,957-row event fact was
  measured with `EXPLAIN (ANALYZE, BUFFERS)`: **3.776 ms execution time**,
  0.070 ms planning time, 14,957 input rows, 2 result rows (2024 and 2025),
  and shared buffers reported as hits. Measurement was made on
  **2026-10-31 19:56:29 UTC**. The execution
  read from cache (`Buffers: shared hit`), is a single query rather than a
  repeated benchmark, and does not include extraction, Python curation,
  dashboard refresh, or end-to-end pipeline latency.
- Data quality/warehouse validation: 14,957 unique events; 1,709 daily
  groups; daily event sum 14,957; zero mismatches; zero unresolved required
  dimension keys (per the recorded OLAP reconciliation).

The Spark prototype processed the 14,957-row input, reconciled annual and
region-daily aggregates against existing OLAP exports, and read back 2 yearly,
96 monthly-region, and 1,709 region-daily Parquet groups. The streaming
prototype published 36 live USGS feed events in a one-shot poll; a repeat poll
published zero new revisions. A synthetic revision test confirmed that a
newer revision upserts one current row in the isolated sink. These are
functional checks, not throughput, latency, availability, resource-cost, or
scaling measurements. Do not compare the single PostgreSQL query time directly
with theoretical latency claims for another stack.

## Trade-off comparison

| Criterion | Current batch: measured/observed | Distributed batch: local prototype | Real-time/streaming: local prototype |
|---|---|---|---|
| Processing speed | One UTC annual PostgreSQL aggregate executed in 3.776 ms on a warm local cache; this is not an end-to-end pipeline timing. No extraction-to-report runtime was recorded. | Spark local-cluster run passed data-quality checks, OLAP parity, and Parquet read-back. No comparable runtime benchmark was run. | Kafka-to-sink event flow and revision upsert were exercised. No end-to-end latency or throughput was measured. |
| Latency | Scheduled/manual batch stages; results become available after extraction, curation, load, and report refresh. Exact end-to-end delay is unmeasured. | One-off batch invocation; no scheduler or latency target is implemented. | Feed polling and continuous consumer are implemented locally, but source update cadence and end-to-end freshness are not measured. |
| Scalability | Single PostgreSQL server and local Python jobs are simple and adequate for the observed 14,957 event rows and 35 MB database. Larger data can require indexing, incremental loading, or larger server resources. | Spark master/worker services and partitioned Parquet output run locally. No scale-out capacity or throughput test exists. | A single local Kafka broker, Spark consumer, and isolated PostgreSQL sink run as a demonstration. No multi-broker or throughput test exists. |
| Cost | Existing local PostgreSQL and project environment have no measured incremental infrastructure charge. Actual power, administration, storage backup, and maintenance costs were not calculated. | Adds cluster compute, object storage, orchestration, monitoring, and skilled operations. No cloud quote or cost measurement was made. | Adds always-on brokers, stream compute, durable sinks, monitoring, and on-call/recovery work. No cost quote or measurement was made. |
| Complexity | Lowest of the three. Existing SQL scripts include validation gates, audit, revision history, transaction boundaries, and reconciliation. | Higher: distributed schemas and formats, partition/retry design, scheduling, cluster operations, access control, and cross-system lineage. | Highest: message delivery semantics, duplicates/revisions, late/out-of-order events, checkpoint recovery, replay, retention, alert review, and reconciliation with batch truth. |
| Reliability | Actual reconciliation is strong for this snapshot (0 daily mismatches and 0 unresolved required keys); batch transaction boundaries make event and aggregate updates atomic. This does not measure uptime or disaster recovery. | Input checks, aggregate parity checks, and Parquet read-back are implemented. Production orchestration, recovery, access control, and availability are not tested. | Producer revision deduplication, consumer checkpoints, watermarking, invalid-message output, and sink upsert are implemented. Production recovery, high availability, and batch reconciliation are not tested. |
| Data volume handling | Verified at 14,957 events, 1,709 aggregate rows, 35 MB database size. Suitability above this is not benchmarked. | Better theoretical fit for very large archives or heavy parallel transforms; adoption should follow measured local bottlenecks, not assumed scale. | Best where continuously arriving events and freshness matter. Streaming is not automatically more suitable for a historical, fixed snapshot. |

### Measurement interpretation

The measured 3.776 ms applies only to one UTC annual aggregation query on this
local PostgreSQL snapshot and returned two year groups. It is not a measured
architecture-wide "batch speed." The project’s historical loading completed
successfully but has no retained comparable wall-clock benchmark. Record
repeatable pipeline timings before making quantitative claims about batch
versus distributed or streaming performance.

## Recommended architecture

### Now: retain batch

1. Keep the official catalog extract as a versioned, immutable input with
   request metadata and a checksum.
2. Continue running data quality and derived-field validation before staging.
3. Keep PostgreSQL as the authoritative dimensional warehouse, including the
   current event fact, revision history, audit batch, and sparse regional
   daily fact.
4. Re-run reconciliation after new approved extracts. Do not count daily
   aggregates together with event-level rows.
5. Continue using the existing OLAP SQL/CSV exports for reporting. Finish and
   validate Power BI Desktop separately if a dashboard is required.

This is the best fit for a two-year, 14,957-event analytical snapshot: the
warehouse and its validation are already working, the workload is
reproducible, and a distributed or always-on stack has no measured
justification at this volume.

### Distributed prototype: keep opt-in

The local Spark job is a reproducible demonstration for the current cleaned
CSV and selected OLAP references. It writes its own Parquet output and does
not modify PostgreSQL. Before production use, add workload benchmarks,
orchestration, durable shared object storage, access controls, monitoring, and
a tested recovery procedure. Preserve parity checks before any consumer
migration.

### Streaming prototype: keep isolated

The local Kafka producer and Spark consumer demonstrate live-feed ingestion
and revision-aware upserts into a separate PostgreSQL database. The stream
sink does not write to or replace the batch warehouse. Before production use,
add service monitoring, tested disaster recovery and replay, retention and
security policies, load/latency measurements, and scheduled reconciliation
against the authoritative batch catalog. Do not present event count thresholds
as earthquake forecasts or warnings.

## Conclusion

The evidence supports **batch as the authoritative and recommended
architecture**, with distributed and streaming as functioning but limited
local prototypes. Data parity and basic event revision flow were verified;
no performance advantage or production readiness has been demonstrated.

## Reproducible read-only checks

Run only against the approved local test database:

```powershell
$psql = 'C:\Program Files\PostgreSQL\18\bin\psql.exe'
& $psql -X -w -U postgres -h localhost -p 5432 -d earthquake_analytics_test -v ON_ERROR_STOP=1 -c "SELECT current_database(), version(); SELECT count(*) AS event_rows, count(DISTINCT usgs_event_id) AS distinct_event_ids FROM earthquake_dw.fact_seismic_event; SELECT count(*) AS region_daily_rows, sum(event_count) AS daily_event_sum FROM earthquake_dw.fact_region_daily_seismicity;"
```

For a one-off query measurement, use `EXPLAIN (ANALYZE, BUFFERS)` on a
read-only representative query and record hardware, cache conditions,
planning/execution time, input rows, and output rows. Do not treat one warm
cache run as a service-level latency guarantee.
