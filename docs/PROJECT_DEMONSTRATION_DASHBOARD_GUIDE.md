# Project Demonstration Dashboard Guide

The Streamlit demonstration is a separate local application from the
documented Power BI dashboard. It reads the existing cleaned catalog,
evaluation reports, saved decision-tree model, and architecture figures. It
does not retrain the regression experiments, modify warehouse data, or
replace Power BI.

## Requirements

- Windows with the organization-approved Python 3.13 installation available
  through the `py` launcher.
- Network access to install the Python packages on first setup.
- Existing project data and report files listed below.

The dashboard uses a separate, ignored `.venv-dashboard` environment. This
keeps dashboard dependencies isolated from the project's existing `.venv`.

## Installation

Run these commands from the project root in PowerShell:

```powershell
if (-not (Test-Path '.\.venv-dashboard\Scripts\python.exe')) {
    py -3.13 -m venv .venv-dashboard
}
$python = '.\.venv-dashboard\Scripts\python.exe'
& $python -m pip install --upgrade pip
& $python -m pip install -r requirements-dashboard.txt
```

The requirements pin scikit-learn to the recorded model version (`1.9.1`) to
reduce serialized-model compatibility issues. Python 3.13.15 was validated
with the saved model and dashboard packages. Keep this environment separate
from the existing project `.venv`.

## Run locally

From the project root:

```powershell
$python = '.\.venv-dashboard\Scripts\python.exe'
& $python -m streamlit run dashboard\app.py
```

The project Streamlit configuration binds the server to `127.0.0.1` only.
Open the local URL printed by Streamlit (normally `http://localhost:8501`).
The sidebar contains seven pages:

1. Project Overview
2. Data Warehouse
3. Data Mining
4. Decision Tree Explorer
5. Regression Analysis
6. Exploratory Analysis
7. Project Explanation & Viva

The EDA page uses the actual cleaned CSV with interactive year and project
region filters. The regression page displays the metrics and saved diagnostics
from the existing report; it does not retrain estimators. The decision-tree
page loads `models/decision_tree/magnitude_band_decision_tree.joblib` and uses
that artifact for the interactive prediction. The dashboard does not connect
to PostgreSQL or present database/OLAP query results.

## Data and result sources

- Cleaned catalog:
  `data/processed/usgs_earthquakes_cleaned.csv`
- Dataset extraction metadata:
  `data/raw/usgs_earthquakes_2024_2025_m4_5.metadata.json`
- Regression metrics and reports:
  `reports/regression_analysis.json`,
  `reports/regression_analysis.md`
- Decision-tree artifact and recorded metrics:
  `models/decision_tree/`,
  `reports/decision_tree/decision_tree_metrics.json`
- Association-rule metrics and rules:
  `reports/association_mining/`
- Existing architecture diagrams:
  `diagrams/part_j_*.svg`
- Pre-change feature audit:
  `reports/dashboard_implementation_audit.md`

The dashboard reads these files in place and does not duplicate the large
catalog or existing model.

## Troubleshooting

### Streamlit or package import errors

- Confirm the dashboard interpreter is used for both installation and
  execution:

  ```powershell
& .\.venv-dashboard\Scripts\python.exe -m pip show streamlit pandas plotly scikit-learn
  ```

- Reinstall the declared dashboard dependencies if a package is missing:

  ```powershell
& .\.venv-dashboard\Scripts\python.exe -m pip install -r requirements-dashboard.txt
  ```

- If Windows Application Control blocks native Python modules from an
  project or `%LOCALAPPDATA%` environment, use an organization-approved
  Python/package environment or ask the administrator to approve the
  required dependencies. Do not disable or bypass the machine's application
  control policy. The dashboard cannot execute until its approved interpreter
  can import NumPy and Pandas.

See [the runtime validation report](../reports/dashboard_runtime_validation.md)
for the tested interpreter, package versions, Windows Application Control
events, page checks, and database-configuration status.

### Dataset or report unavailable

The overview, EDA, mining, regression, and model pages require their
corresponding existing project files. Restore the original project artifact
or rerun its documented analysis script; the dashboard reports unavailable
artifacts rather than substituting example data or scores.

### Decision-tree loading or version warning

Use the dashboard environment and its pinned scikit-learn requirement.
Serialized scikit-learn estimators are version-sensitive. If the artifact
still cannot be loaded, the page displays the recorded report metrics and
explains that interactive inference is unavailable; it does not train a
replacement model.

### Port already in use

Select another local port:

```powershell
& $python -m streamlit run dashboard\app.py --server.port 8502
```

The loopback-only project setting remains in effect when changing the port.

## Scope and interpretation

The existing dataset includes global USGS catalog events with magnitude at
least 4.5 from 2024–2025. The existing decision tree classifies recorded
events, and the regression experiment estimates catalog magnitude for
recorded events. Neither is an earthquake forecast or warning. The
distributed and streaming architectures are proposals; this dashboard does
not deploy Spark, Citus, Kafka, ClickHouse, or Grafana.
