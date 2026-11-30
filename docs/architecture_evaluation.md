# Part J — Architecture evaluation

## Executive decision

For the current Earthquake Analytics snapshot, retain the **existing batch
architecture**: the USGS catalog extract and preserved CSVs, Python quality
and analytics jobs, and the PostgreSQL 18 dimensional warehouse. The
implemented system already supports repeatable validation, event-level and
daily-region analysis, OLAP exports, and modeling on the current catalog
volume. A distributed cluster or continuously running stream processor would
add operational cost and failure modes without a demonstrated present
workload requirement.

The distributed and streaming architectures below are **future designs**, not
implemented project components. Consider distributed processing only if
measured growth or job runtime exceeds the capacity of the current single
PostgreSQL/Python workflow. Add streaming only if users require explicitly
fresh event updates or operational monitoring; it does not replace periodic
catalog backfill, revision handling, and warehouse reconciliation.

## Inspected project state

Evidence was inspected in the actual project files and the local test database:

- The project root has `data`, `src`, `sql`, `reports`, `models`, `notebooks`,
  `diagrams`, `dashboards`, `streaming`, and `docs`. `diagrams` and
  `streaming` had no existing implementation artifacts. There is no separate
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
- No Kafka, Spark, ClickHouse, Grafana, distributed execution engine, or live
  consumer/producer was found in the inspected project tree. The existing
  project therefore does not implement Parts D/E infrastructure.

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
2. [Proposed distributed batch architecture](../diagrams/part_j_distributed_architecture.svg) —
   a scale-out option using partitioned ingestion, object storage, Spark,
   ClickHouse, and BI.
3. [Proposed streaming architecture](../diagrams/part_j_streaming_architecture.svg) —
   a future Kafka/Spark Structured Streaming design with durable storage,
   batch reconciliation, and operational dashboards.

The proposed technologies are examples of one possible design, not required
packages and not claims of installed or tested software.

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

There are **no measured Spark/Kafka/ClickHouse comparisons** and no measured
end-to-end processing/streaming latency, throughput, availability, resource
cost, or scaling curve. Qualitative future-architecture comparisons below are
engineering expectations, not test results. Do not compare the single
PostgreSQL query time directly with theoretical latency claims for another
stack.

## Trade-off comparison

| Criterion | Current batch: measured/observed | Distributed batch: future design | Real-time/streaming: future design |
|---|---|---|---|
| Processing speed | One UTC annual PostgreSQL aggregate executed in 3.776 ms on a warm local cache; this is not an end-to-end pipeline timing. No extraction-to-report runtime was recorded. | Parallel partition processing can improve throughput for sufficiently large inputs or expensive jobs. At the present 14,957-row snapshot, cluster setup and coordination are likely to outweigh compute savings; no benchmark was run. | Can process updates continuously and reduce data freshness delay, but end-to-end latency depends on source update cadence, broker, processing, sink, and dashboard refresh. No latency has been measured. |
| Latency | Scheduled/manual batch stages; results become available after extraction, curation, load, and report refresh. Exact end-to-end delay is unmeasured. | Usually micro-batch or scheduled batch delivery; freshness depends on schedule and orchestration. No schedule/latency is implemented. | Lower freshness delay is possible when a source emits updates and all services remain healthy. This is a design goal, not a measured SLA. |
| Scalability | Single PostgreSQL server and local Python jobs are simple and adequate for the observed 14,957 event rows and 35 MB database. Larger data can require indexing, incremental loading, or larger server resources. | Workers and object storage can scale horizontally, subject to partition quality, shuffle cost, and service sizing. There are no current cluster metrics or tested capacity limits. | Kafka partitions and processing workers can scale consumption; partition keys, ordering, state, backpressure, and hot keys constrain scaling. No throughput test exists. |
| Cost | Existing local PostgreSQL and project environment have no measured incremental infrastructure charge. Actual power, administration, storage backup, and maintenance costs were not calculated. | Adds cluster compute, object storage, orchestration, monitoring, and skilled operations. No cloud quote or cost measurement was made. | Adds always-on brokers, stream compute, durable sinks, monitoring, and on-call/recovery work. No cost quote or measurement was made. |
| Complexity | Lowest of the three. Existing SQL scripts include validation gates, audit, revision history, transaction boundaries, and reconciliation. | Higher: distributed schemas and formats, partition/retry design, scheduling, cluster operations, access control, and cross-system lineage. | Highest: message delivery semantics, duplicates/revisions, late/out-of-order events, checkpoint recovery, replay, retention, alert review, and reconciliation with batch truth. |
| Reliability | Actual reconciliation is strong for this snapshot (0 daily mismatches and 0 unresolved required keys); batch transaction boundaries make event and aggregate updates atomic. This does not measure uptime or disaster recovery. | Potential worker retry and object durability benefits, but reliability depends on orchestrator, storage, checkpointing, and operations. Not implemented or tested. | Durable queues/replay can protect against temporary sink outages, but duplicate/late/revised events need idempotent handling and the system has more failure points. Not implemented or tested. |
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

### Future: add distributed batch only when justified

If catalog history expands substantially, benchmark source extraction,
cleaning, loading, and representative analytical workloads first. If a
repeatable bottleneck remains after appropriate indexing, incremental
processing, and query tuning, pilot partitioned files in object storage and
Spark transformations. Preserve the PostgreSQL dimensional model or create a
documented serving mart. Reconcile all outputs back to event IDs and regional
daily aggregates before switching consumers. Require a measured cost/runtime
benefit and recovery procedure.

### Future: add streaming only for a freshness requirement

If the intended product needs a near-real-time view of newly reported or
updated events, prototype a separate ingestion path with a durable broker and
idempotent consumer. Preserve raw messages, event IDs, event/update times,
source metadata, checkpoints, and replay capability. Define late update,
deduplication, and revision policies. Keep periodic ComCat batch
reconciliation as the authoritative correction/backfill path. Expose data
freshness and system lag in any operational dashboard. Do not present event
count thresholds as earthquake forecasts or warnings.

## Conclusion

The evidence supports **batch as the current and recommended architecture**.
The project has verified data integrity and sufficient warehouse behavior for
its current scale. Distributed processing is a conditional future option for
measured volume/compute constraints. Streaming is a conditional future option
for an explicitly requested freshness use case. Their expected strengths are
design-level trade-offs only; they are not implemented performance results.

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
