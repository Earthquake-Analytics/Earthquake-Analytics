# Dashboard Runtime Validation

**Validation date:** 2026-11-26  
**Project environment:** Windows, 64-bit  
**Outcome:** The dashboard starts in a separate Python 3.13 environment; all
seven requested imports, cleaned-data loading, saved-model inference, and all
eight sidebar pages passed. The PostgreSQL page rendered its setup guidance,
but no live database connection was available or attempted.

This validation is a snapshot from before the Database & OLAP page was removed
from the dashboard navigation. The current dashboard exposes seven pages.

## Environment and compatibility

| Environment | Interpreter | Result |
|---|---|---|
| Existing project `.venv` | Python 3.14.7, based on the installed PythonCore interpreter | Left unchanged. Its native NumPy/Pandas imports were previously blocked by Code Integrity; the environment also lacks Plotly and Streamlit. |
| New `.venv-dashboard` | Python 3.13.15, based on `C:\Users\Nachiket\AppData\Local\Programs\Python\Python313\python.exe` | Created for this validation and successfully ran the dashboard. The base interpreter and venv launcher both have valid Python Software Foundation Authenticode signatures. |
| Separate `%LOCALAPPDATA%` Python 3.14 environment | Python 3.14.7 | Earlier fresh import checks passed, but Code Integrity denials were recorded for several `cp314` extensions. It is not the recommended dashboard environment. |

The selected package wheels match CPython 3.13 (`cp313-win_amd64` where
compiled wheels are used). The saved decision-tree metadata records
scikit-learn `1.9.1`, which matches the dashboard requirement and installed
version. `pip check` reported **no broken requirements**.

### Requested individual imports

Each package was imported independently using `.venv-dashboard`:

| Import | Version | Result |
|---|---:|---|
| `numpy` | 2.5.5 | Pass |
| `pandas` | 3.1.1 | Pass |
| `matplotlib` | 3.11.2 | Pass |
| `seaborn` | 0.13.2 | Pass |
| `plotly` | 6.9.0 | Pass |
| `sklearn` | 1.9.1 | Pass |
| `streamlit` | 1.67.0 | Pass |

SciPy `1.18.1`, a scikit-learn dependency, also imported successfully.

## Windows Application Control findings

The earlier Python 3.14 import failures were Code Integrity enforcement, not a
Python ABI mismatch. Code Integrity Operational events **3033** and **3077**
reported that native extensions did not meet enterprise signing requirements
under policy ID
`{0283ac0f-fff1-49ae-ada1-8a933130cad6}`. The affected NumPy/Pandas files
recorded in those events were:

- `numpy\random\bit_generator.cp314-win_amd64.pyd`
- `pandas\_libs\window\indexers.cp314-win_amd64.pyd`
- `pandas\_libs\interval.cp314-win_amd64.pyd`
- `pandas\_libs\sparse.cp314-win_amd64.pyd`
- `pandas\_libs\tslib.cp314-win_amd64.pyd`

The implicated extension files were reported as unsigned. In the new Python
3.13 environment, no new NumPy or Pandas block was recorded during the final
checks. The log did record enterprise-signing denials for:

- `scipy\spatial\transform\_rigid_transform_cy.cp313-win_amd64.pyd`
- `scipy\integrate\_dop.cp313-win_amd64.pyd`

Those two files also report `NotSigned` when checked. Despite these SciPy
events, separate `scipy` and `sklearn` imports, the saved model prediction,
and dashboard runtime checks all succeeded. The evidence therefore confirms
the policy is still enforced for some native-extension loads, while showing
that the required dashboard functions passed in this run. No Windows security
setting or policy was changed.

If a later run blocks a required operation, the safe next step is to ask the
organization administrator for an approved Python/package environment or
approval of the required package builds. Do not disable or bypass Application
Control.

## Existing project data and model

- `data/processed/usgs_earthquakes_cleaned.csv` loaded successfully: **14,957
  rows × 33 stored columns**.
- `dashboard.utils.data.load_cleaned_data()` returned **14,957 rows × 36
  columns**, including three dashboard-derived UTC time columns. Observed
  event timestamps span `2024-01-01 00:37:09.096 UTC` to
  `2025-12-31 23:04:28.213 UTC`.
- `models/decision_tree/magnitude_band_decision_tree.joblib` loaded without a
  scikit-learn version warning. The saved pipeline uses entropy, has 2,959
  nodes and depth 30, and produced `Light (4.5-<5.0)` for an existing
  cleaned-catalog row.
- No source data or model artifact was modified.

## Streamlit execution and page validation

The application was run locally with:

```powershell
& .\.venv-dashboard\Scripts\python.exe -m streamlit run dashboard\app.py `
  --server.address 127.0.0.1 --server.port 8501 --server.headless true
```

The server started on loopback and returned HTTP **200**. `streamlit.testing`
rendered the default page without an exception. Browser validation navigated
through each sidebar entry; every expected page heading appeared, page content
was nonempty, no Streamlit exception was present, and no failed network
requests occurred during sidebar navigation.

| Page | Rendered heading | Result |
|---|---|---|
| Project Overview | Earthquake and Seismic Event Analytics | Pass |
| Data Warehouse | Data Warehouse Architecture | Pass |
| Data Mining | Data Mining | Pass |
| Decision Tree Explorer | Decision Tree Explorer | Pass |
| Regression Analysis | Regression Analysis | Pass |
| Exploratory Analysis | Exploratory Data Analysis | Pass |
| Database & OLAP | Database and OLAP | Pass |
| Project Explanation & Viva | Project Explanation and Viva | Pass |

The initial Streamlit check found all callable pages sharing an inferred
`/render` URL path. `dashboard/app.py` now assigns each page a distinct
`url_path`; the application reran successfully afterward.

Streamlit emitted non-blocking API deprecation warnings for
`use_container_width` and `st.components.v1.html`. They did not prevent the
pages from rendering.

## PostgreSQL status and scope

No `.env` file or `DATABASE_URL`/`PG*` environment variables were configured.
The PostgreSQL page displayed its setup instructions. **No database
connection, query, or write was performed**, and no database was modified.

## How to reproduce

From the project root in PowerShell:

```powershell
if (-not (Test-Path '.\.venv-dashboard\Scripts\python.exe')) {
    py -3.13 -m venv .venv-dashboard
}
$python = '.\.venv-dashboard\Scripts\python.exe'
& $python -m pip install -r requirements-dashboard.txt
& $python -m streamlit run dashboard\app.py
```

Use the organization-approved Python 3.13 interpreter. If Code Integrity
blocks a required native extension, stop and request an approved package
environment or administrator approval; do not alter system security settings.
