# Dashboard implementation audit

**Audit scope:** existing project files, source code, reports, notebooks,
diagrams, and SQL definitions inspected before adding the demonstration
dashboard.

## Executive summary

The project is an existing USGS catalog analysis and **batch PostgreSQL data
warehouse** implementation. It contains a cleaned 2024–2025 catalog, Python
exploration and mining workflows, saved evaluation reports, a serialized
scikit-learn classification pipeline, warehouse DDL/load/validation/OLAP SQL,
and Power BI build documentation and CSV exports. The documented initial
warehouse snapshot has been loaded and reconciled.

There is no Streamlit dashboard, dependency manifest, or `.pbix` file in the
inspected project. Spark/Citus distributed processing and Kafka/Spark
Structured Streaming/ClickHouse/Grafana are design proposals, not implemented
or measured systems. No algorithm is counted as implemented based only on a
proposal or a mention in documentation.

## Implemented features

### Dataset and preprocessing

- Official source: USGS Earthquake Hazards Program FDSN Event Web Service
  (ComCat), queried globally for **2024-01-01 through 2025-12-31 UTC** and
  **magnitude ≥ 4.5**.
- Raw data: `data/raw/usgs_earthquakes_2024_2025_m4_5.csv` contains **14,957
  rows and 22 source attributes**. Its metadata records a successful count
  preflight/postflight and extraction timestamp `2026-10-28T16:16:43Z`.
- Cleaned data: `data/processed/usgs_earthquakes_cleaned.csv` contains **14,957
  rows and 33 columns** (the 22 source attributes plus 11 derived fields).
  The observed event timestamps span `2024-01-01T00:37:09.096Z` through
  `2025-12-31T23:04:28.213Z`; magnitude spans **4.5–8.8** and depth
  **0–669.556 km**. Six optional measurement fields contain blanks; the
  cleaning report says they were retained without imputation and no records
  were excluded.
- Existing processing and visual outputs are produced by
  `src/download_usgs_data.py` and `src/profile_and_clean_data.py`. The
  processing report documents quality checks, derived bands and regions, and
  static EDA figures.

### Regression analysis

`src/regression_analysis.py` trains on UTC 2024 (**6,397 rows**) and evaluates
on the 2025 holdout (**8,560 rows**), using the cleaned 14,957-row dataset.
It compares the following actual estimators; the first is a baseline, not a
regression algorithm:

| Implemented estimator | Holdout MAE | MSE | RMSE | R² |
|---|---:|---:|---:|---:|
| Training-mean `DummyRegressor` baseline | 0.2635 | 0.1366 | 0.3696 | -0.0021 |
| Simple `LinearRegression` (depth only) | 0.2632 | 0.1364 | 0.3693 | -0.0004 |
| Multiple `LinearRegression` | 0.1996 | 0.0862 | 0.2936 | 0.3676 |
| `Ridge` regression (`alpha=10`) | 0.1991 | 0.0858 | 0.2930 | 0.3703 |
| `RandomForestRegressor` (300 trees, minimum leaf 5) | 0.1777 | 0.0713 | 0.2671 | 0.4768 |

The evaluated target is catalog `mag`. The multiple-feature models use depth,
latitude, longitude, `nst`, `gap`, `rms`, `RegionGroup`, event `type`, and
network `net`; missing catalog-quality measurements are imputed in the fitted
training pipeline. The selected model by holdout RMSE is Random Forest.
Actual metrics and experiment details are in
`reports/regression_analysis.json` and
`reports/regression_analysis.md`; actual-vs-predicted and residual diagnostic
figures are in `reports/figures/`.

The analysis is retrospective magnitude estimation for already cataloged
events in a magnitude-filtered dataset; it is not earthquake occurrence
prediction or warning. The report explicitly cautions that `nst`, `gap`, and
`rms` are post-detection catalog descriptors and that the two-year holdout
does not establish durable future generalization.

### Data mining and classification

The inspected mining implementations are:

1. **Apriori association-rule mining** in
   `src/association_mining/association_rules.py`, using `mlxtend.apriori`
   and `mlxtend.frequent_patterns.association_rules`. Each of **14,957**
   catalog rows is a categorical transaction of seven selected fields. The
   actual selected thresholds are support **0.01** and confidence **0.90**;
   the run found **245 rules** and exported the top **100**. Results and
   threshold experiments are recorded in
   `reports/association_mining/association_metrics.json`,
   `association_summary.md`, and `association_rules.csv`. These are
   retrospective co-occurrences, not causal findings or earthquake
   predictions.
2. **Magnitude-band classification** in
   `src/decision_tree/decision_tree_analysis.py`, using a scikit-learn
   `DecisionTreeClassifier` pipeline. Grid search evaluated both `gini` and
   `entropy`; the saved/best model uses **entropy**, no maximum depth, and
   `min_samples_leaf=5`. Its target is `MagnitudeBand`; its nine original
   inputs are depth, latitude, longitude, month, hour, event type, network,
   region group, and day/night band. It uses imputation and one-hot encoding.
   The class counts are 11,320 Light; 3,393 Moderate; 218 Strong; 25 Major;
   and one Great. On the 2,992-row holdout, reported accuracy is **0.6658**,
   macro F1 **0.2193**, and weighted F1 **0.6579**. The sole Great record is
   held in training and has no test support. Exact per-class results and
   confusion matrix are in `reports/decision_tree/decision_tree_metrics.json`
   and the accompanying report/figures.

The serialized pipeline is
`models/decision_tree/magnitude_band_decision_tree.joblib`; its metadata
records the model features, classes, selected criterion, and scikit-learn
version. The source and reports establish a scikit-learn DecisionTree
implementation; they do **not** establish a separate ID3 or C4.5
implementation. The selected entropy criterion alone does not make it ID3 or
C4.5. It is scikit-learn's binary CART-style tree configured with entropy;
Gini was a tuning candidate but is not the selected model criterion. No
separate ID3 or C4.5 implementation was found. The
saved model's actual runtime visualization and prediction behavior require a
working compatible Python environment to load and inspect.

## Partially implemented features

### Data warehouse, ETL, and OLAP

- PostgreSQL DDL and ETL scripts are present under `sql/`: schemas, staging,
  audit/history, dimensions, facts, constraints/indexes, dimension loads,
  staging validation, transactional event-fact load, regional-daily refresh,
  reconciliation, OLAP queries, validation, and local CSV export.
- The documented database is **`earthquake_analytics_test`** and the
  warehouse schema is **`earthquake_dw`**; `earthquake_stage` is the staging
  schema. The documented/tested model has event-grain
  `fact_seismic_event` (one current row per USGS ID), sparse Region × UTC Date
  `fact_region_daily_seismicity`, conformed dimensions, ETL batch audit, and
  event revision history.
- Documented initial snapshot: **14,957** event-fact rows and **1,709** daily
  region-date rows. The recorded validation reports matching daily totals,
  zero aggregate mismatches, and no unresolved required dimension keys.
- Ten OLAP CSV exports, SQL examples, validation scripts, a findings report,
  and a results PDF exist. The dimensions include date, time, region,
  location, magnitude/depth band, magnitude type, event type, and catalog
  source (used in multiple roles).
- The repository documents successful database execution and validation, but
  the dashboard audit environment does not have the PostgreSQL CLI available;
  a live database connection was not independently re-established during this
  file/source audit.

### Existing dashboard and architecture work

- Power BI has a detailed manual three-page build guide, a checklist, and
  warehouse exports. The guide explicitly says that a `.pbix` was not
  assembled/tested and that the Power BI connector/authentication/refresh
  steps remain manual.
- Existing figures cover magnitude, depth, time, geographic epicenters,
  regression diagnostics, association mining, and decision-tree results.
- `diagrams/` contains batch, distributed, and streaming architecture
  diagrams. `docs/architecture_evaluation.md` identifies batch as the current
  implementation and the other two as proposals.
- The repository has no root requirements/pyproject manifest. A local
  `.venv` is present; during this audit its native pandas import was blocked
  by a Windows Application Control policy, so analysis/model runtime checks
  could not be completed with that interpreter.

## Missing features

- No interactive Streamlit application, page modules, reusable dashboard
  components, dashboard-specific configuration, or local run guide.
- No dashboard environment-variable template or dashboard dependency
  manifest.
- No verified dashboard-side read-only PostgreSQL connection or live table
  counts/query outputs.
- No Spark distributed job, partitioned distributed warehouse, Citus
  deployment, Kafka producer/consumer, Spark Structured Streaming job,
  ClickHouse sink, or Grafana dashboard was found in the implementation
  folders. These are future architecture concepts, not completed features.
- No `ID3` or `C4.5` implementation was found. Do not label the existing
  entropy-configured scikit-learn classifier as either.
- No separate automated project test suite or dashboard UI validation setup
  was found in the inspected tree.

## Evidence locations

- Project inventory and status: `README.md`.
- Dataset source and filters: `docs/dataset_source.md`,
  `data/raw/usgs_earthquakes_2024_2025_m4_5.metadata.json`.
- Cleaning: `src/profile_and_clean_data.py`,
  `reports/phase2_data_quality_report.md`.
- Regression: `src/regression_analysis.py`,
  `reports/regression_analysis.md`,
  `reports/regression_analysis.json`.
- Association mining: `src/association_mining/association_rules.py`,
  `reports/association_mining/`.
- Decision tree: `src/decision_tree/decision_tree_analysis.py`,
  `models/decision_tree/`, `reports/decision_tree/`.
- Warehouse and OLAP: `sql/`, `reports/olap_findings.md`,
  `reports/olap_exports/`.
- Power BI and architecture status: `docs/powerbi_dashboard_guide.md`,
  `docs/architecture_evaluation.md`, `diagrams/`.
