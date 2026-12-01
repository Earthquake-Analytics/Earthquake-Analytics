# Final Project Demonstration and Viva Guide

## Demonstration sequence

1. **Introduce the problem.** Explain that the project organizes historical
   USGS earthquake catalog events for repeatable analysis; it does not forecast
   earthquakes or issue warnings.
2. **Show the source data.** Open
   `data/processed/usgs_earthquakes_cleaned.csv` and the Phase 2 quality
   report. The verified snapshot has 14,957 records and 33 attributes.
3. **Explain the batch warehouse.** Show the existing PostgreSQL schemas,
   event fact, regional-daily fact, dimensions, and ETL audit/history tables.
   The existing batch database is the authoritative historical warehouse.
4. **Demonstrate OLAP.** Open
   `reports/olap_exports/annual_trends.csv` and
   `region_daily_counts.csv`, then describe the grain and aggregation rules.
5. **Demonstrate distributed processing.** From the project root, run
   `docker compose --profile distributed run --use-aliases --build --rm spark-batch`.
   Point out the annual and region-daily reconciliation messages and the
   partitioned Parquet outputs in the separate
   `earthquake_spark_lakehouse_data` volume.
6. **Demonstrate streaming safely.** Start Kafka, the isolated streaming
   database, and Spark using the commands in the README. Send a uniquely
   named `SYNTHETIC-DEMO-*` event and query
   `streaming.earthquake_events_live`. Show `is_synthetic=true` and explain
   that it is test data, not an earthquake observation. Start the live USGS
   producer only when a live-feed demonstration is intended.
7. **Show the dashboard and model reports.** Open the Streamlit dashboard
   separately from Power BI and use the existing saved decision-tree and
   regression-analysis artifacts. If Windows Application Control blocks
   native extensions, present the saved reports rather than changing system
   security policy.
8. **Close with limitations.** Identify the one-node local Kafka setup, lack
   of high availability, live-feed cadence, historical snapshot limits, and
   unmeasured performance comparisons.

## Viva questions and concise answers

### Problem, data, and preprocessing

1. **What problem does the project address?**
   It turns a USGS earthquake catalog snapshot into a reproducible,
   multidimensional warehouse for descriptive analytics and retrospective
   data-mining experiments.

2. **What is the main objective?**
   To demonstrate catalog collection, cleaning, dimensional modeling, ETL,
   OLAP, batch/distributed processing, streaming ingestion, visualization,
   and exploratory modeling without overstating predictive capability.

3. **Where does the source data come from?**
   The historical source is the USGS FDSN Event Web Service (ComCat). The
   streaming producer reads the configured USGS GeoJSON feed.

4. **What is the scope of the historical dataset?**
   The cleaned snapshot covers 2024-01-01 through 2025-12-31 UTC and the
   documented extraction filter is magnitude 4.5 or greater.

5. **How many rows and columns are in the cleaned snapshot?**
   It contains 14,957 event records and 33 columns in the verified project
   snapshot.

6. **Why is this not an earthquake prediction dataset?**
   It contains cataloged events and post-event measurements. Several model
   inputs are known only after an event, so results are retrospective
   estimation/classification, not pre-event prediction or warning.

7. **What does preprocessing do?**
   It validates the downloaded catalog, keeps missing optional measurements
   explicit, derives documented time/depth/magnitude/region categories, and
   writes a separate cleaned CSV without altering the raw source.

8. **Why should missing optional values not be replaced with zero?**
   Zero would mean a measured value rather than “not reported” and could
   distort statistics and model behavior.

### Warehouse, ETL, and OLAP

9. **What is ETL?**
   Extract obtains the catalog; transform validates, cleans, types, and
   derives fields; load stages and commits the approved rows into dimensions
   and facts.

10. **Why use a staging schema?**
    Staging keeps source values available for validation before casting and
    loading warehouse records, so malformed data can be rejected before
    changing facts.

11. **Which database schemas are used by the batch warehouse?**
    `earthquake_stage` holds ETL staging rows; `earthquake_dw` holds audit,
    history, dimensions, facts, and reporting objects.

12. **What is the grain of the event fact?**
    One current row per USGS event ID. A later catalog revision updates that
    event rather than counting it as a new event.

13. **What is the grain of the regional-daily fact?**
    One sparse row per observed project-defined region and UTC date.

14. **Why keep two fact tables?**
    They represent different grains: individual events versus daily regional
    aggregates. Joining them directly for event counts can multiply rows.

15. **What is a dimension table used for?**
    It stores descriptive categories such as date, time, region, location,
    magnitude/depth bands, event type, and catalog source for filtering and
    grouping facts.

16. **How are revisions handled in the batch warehouse?**
    The ETL compares the incoming event with the current event, records
    changes in history, updates the current row, refreshes the daily fact,
    and records batch status in a transaction.

17. **What is reconciliation?**
    It independently compares source and warehouse counts, keys, dimensions,
    and grouped measures so successful command completion alone is not
    treated as proof of correctness.

18. **What does OLAP mean here?**
    Online Analytical Processing means interactive multidimensional analysis
    such as yearly trends, monthly summaries, regional rollups, and
    magnitude/depth distributions.

19. **Why are averages not additive?**
    An average must be recomputed from its sum and valid-value count; summing
    averages across groups gives a generally incorrect result.

20. **How is the current warehouse protected during demonstrations?**
    The original PostgreSQL service, its `earthquake_pg_dw_data` volume, and
    its fact tables remain separate. Spark writes Parquet to another volume;
    streaming writes to a different PostgreSQL database and volume.

### Distributed processing

21. **What role does Apache Spark play?**
    Spark reads the cleaned CSV in parallel, validates required event fields,
    computes yearly/monthly/region-daily aggregates, and writes Parquet
    summaries.

22. **What does partitioning mean in the Spark output?**
    Parquet summary folders are partitioned by UTC event year so consumers
    can select year ranges without scanning every partition.

23. **How is Spark output checked?**
    The annual and region-daily aggregates are compared with existing OLAP
    exports; written Parquet datasets are read back and their row counts
    checked.

24. **Does using Spark prove this project is faster?**
    No. It demonstrates distributed processing and output parity. A speed
    claim requires a controlled, repeatable benchmark that includes workload,
    hardware, cache conditions, and end-to-end timings.

25. **Why is Citus not part of this Compose stack?**
    The existing warehouse uses PostgreSQL 18, while the published Citus
    Docker tags inspected for this project did not include a PostgreSQL 18
    image. Downgrading or replacing the existing service would risk validated
    work.

### Streaming

26. **What is Kafka's role?**
    Kafka durably buffers event messages in a topic so the producer and Spark
    consumer can operate independently and messages can be replayed.

27. **What does the producer publish?**
    In live mode it polls the USGS 4.5+ day GeoJSON feed and publishes event
    ID, origin/update times, location, magnitude/depth when present, source,
    and ingestion time.

28. **How does the producer avoid repeatedly publishing the same snapshot
    event?**
    It stores the latest acknowledged update timestamp for each event ID in
    a separate persistent SQLite state volume. A newer revision is still
    published.

29. **Why include both origin time and update time?**
    Origin time describes when the earthquake occurred; update time describes
    when the catalog record changed. They support event-time analysis and
    revision ordering respectively.

30. **What does Spark Structured Streaming do?**
    It reads Kafka messages continuously, parses and validates the JSON,
    separates invalid messages, deduplicates event revisions within its
    watermark, and writes valid updates to the isolated sink.

31. **What is a checkpoint?**
    It is persistent stream-processing state and progress metadata used to
    resume a query after a restart. Deleting the checkpoint volume changes
    replay behavior and should not be routine cleanup.

32. **How are duplicate or replayed messages handled?**
    Spark uses a persistent checkpoint and event/update deduplication; the
    sink uses a primary key on event ID and only applies an update whose
    source update time is at least as recent as the stored version.

33. **What is the dead-letter output for?**
    Invalid or malformed Kafka records are written separately with their raw
    payload and error reason, rather than silently discarded or inserted as
    valid events.

34. **How can the stream be tested without claiming fake data is real?**
    Send a uniquely named `SYNTHETIC-DEMO-*` event through explicit synthetic
    mode. Its source and `is_synthetic` flag remain visible in the sink.

35. **Is the local Kafka deployment highly available?**
    No. It is a single-node KRaft demonstration with replication factor one;
    production availability would require a multi-broker design and
    operational monitoring.

36. **Does this stream replace the historical batch load?**
    No. The daily feed is limited in scope and cadence. Batch extraction and
    reconciliation remain necessary for historical coverage and corrections.

### Data mining, dashboard, and limitations

37. **Which regression approaches are present in the project?**
    The existing experiment compares a training-mean baseline, simple linear
    regression, multiple linear regression, Ridge regression, and Random
    Forest regression. Its report contains the actual holdout metrics.

38. **Which metrics are reported for regression?**
    MAE, MSE, RMSE, and R-squared on the documented 2025 holdout.

39. **What does the Decision Tree model classify?**
    It classifies the recorded event's `MagnitudeBand` from the saved
    scikit-learn `DecisionTreeClassifier` pipeline. It is not presented as
    ID3 or C4.5.

40. **Why are training and test periods separated?**
    Training uses 2024 and evaluation uses the 2025 holdout, making the
    experiment more temporally representative than a random split across
    both years.

41. **What does Apriori contribute?**
    It finds frequent combinations of categorical event attributes and
    reports support, confidence, and lift. These are associations, not causal
    relationships or predictions.

42. **How does the Streamlit dashboard relate to Power BI?**
    Streamlit is a separate local project-demonstration application; it does
    not replace the Power BI documentation or create a `.pbix` file.

43. **What are the main limitations?**
    The catalog is a finite historical snapshot, event observations can be
    revised, region grouping is project-defined, the streaming feed is
    limited, the local stack is not highly available, and no controlled
    distributed-versus-batch performance study is claimed.

44. **What is a safe future extension?**
    Add monitored multi-broker operation and a documented sink migration only
    after requirements, compatibility, security, and recovery procedures are
    reviewed; preserve batch reconciliation as the historical source of truth.

## Runtime and evidence note

Use the current-state audit and the runtime logs generated by the documented
Compose commands for demonstration evidence. Do not describe a service as
verified unless it was started and its output checked in the current
environment. Keep the synthetic/live distinction visible in slides and
screenshots.
