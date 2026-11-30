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
[proposed distributed](diagrams/part_j_distributed_architecture.svg), and
[proposed streaming](diagrams/part_j_streaming_architecture.svg) diagrams.
Only the batch warehouse is implemented; distributed and streaming designs
are proposals, not tested components.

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
page. It does not replace the Power BI work or implement the proposed
distributed/streaming stacks.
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
