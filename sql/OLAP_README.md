# OLAP analytics and Power BI exports

This analytics layer uses the completed PostgreSQL warehouse. It does not
reload or change warehouse data.

## Database and measure rules

All scripts guard against a current database other than
`earthquake_analytics_test`. Run them with PostgreSQL 18 `psql` from the
project root. The scripts use read-only `SELECT` queries; the export script
uses client-side `\copy` to write local CSV files.

- Use `fact_seismic_event` for event-level aggregations. Its grain is one
  current row per USGS event ID.
- Use `fact_region_daily_seismicity` for regional daily counts. Its grain is
  one observed Region × UTC Date. Do not join this aggregate to the event fact
  when counting events; doing so would multiply event rows.
- Join facts to their dimensions with surrogate keys. Event time is UTC and
  `dim_date` provides year/month/day drill-down.
- Magnitude and depth are non-additive. Use `AVG`, `MAX`, or `MIN`; never sum
  these measures as if they were totals. Regional averages across multiple
  dates must be weighted from sums and valid counts (or recomputed from event
  rows).
- Strong magnitude >= 6, significant magnitude >= 7, and shallow depth < 70
  km are project-defined assumptions carried from Phase 2, not USGS rules.
- Region names are the coarse Phase 2 `RegionGroup`, not official tectonic
  regions. The annual pivot query explicitly names the four current values.

## Queries

`40_olap_analytics.sql` runs nine result sets:

1. Annual trend and threshold counts.
2. Monthly trend.
3. Sparse Region × UTC Date counts and measures.
4. Magnitude-band and 5. depth-band distributions by year.
6. Regional yearly/monthly average and maximum magnitude comparisons.
7. Event-type comparison diced by region and magnitude band.
8. Year → month → day drill-down/roll-up using `GROUPING SETS`.
9. Annual region pivot, followed by a concrete 2025 slice/dice example.

`41_validate_olap.sql` is a repeatable read-only gate. It fails unless the
initial batch succeeded, event fact has 14,957 unique events, UTC dates and
magnitude range match the initial-snapshot references, annual counts match
the documented Phase 2 values, daily totals agree, every Region × UTC Date
aggregate agrees with an independent derivation from the event fact, and
required dimension keys resolve.

## Run and export

From the project root in PowerShell:

```powershell
$psql = 'C:\Program Files\PostgreSQL\18\bin\psql.exe'
& $psql -X -w -U postgres -h localhost -p 5432 -d earthquake_analytics_test -v ON_ERROR_STOP=1 -f sql\41_validate_olap.sql
& $psql -X -w -U postgres -h localhost -p 5432 -d earthquake_analytics_test -v ON_ERROR_STOP=1 -f sql\40_olap_analytics.sql
New-Item -ItemType Directory -Force reports\olap_exports | Out-Null
& $psql -X -w -U postgres -h localhost -p 5432 -d earthquake_analytics_test -v ON_ERROR_STOP=1 -f sql\42_export_powerbi.sql
```

The CSV outputs go under `reports\olap_exports\`:

| File | Grain / use |
|---|---|
| `annual_trends.csv` | UTC year; counts, average/maximum magnitude, average depth |
| `monthly_trends.csv` | UTC year and month; event trend and threshold counts |
| `region_daily_counts.csv` | Observed Region × UTC Date |
| `region_month_summary.csv` | Region × UTC year × month |
| `magnitude_distribution.csv` | UTC year × magnitude band |
| `depth_distribution.csv` | UTC year × depth band |
| `event_type_summary.csv` | UTC year × event type |
| `date_drilldown_rollup.csv` | Year, month, and day grouping levels |
| `annual_region_pivot.csv` | UTC year with four current RegionGroup columns |
| `event_dice_summary.csv` | Year × region × event type × magnitude band × depth band |

The export script overwrites files with those names when rerun. It does not
write to PostgreSQL. Re-run the validation and query files after refreshing
the warehouse so these extracts reflect the current event fact.

## Power BI connection

For an exact three-page layout, relationship matrix, DAX definitions, and
Power BI validation checklist, see
[`docs/powerbi_dashboard_guide.md`](../docs/powerbi_dashboard_guide.md).

1. Install/use the PostgreSQL connector available in Power BI Desktop and
   connect to server `localhost:5432`, database `earthquake_analytics_test`.
   Use the PostgreSQL account configured locally; do not put credentials in
   this repository.
2. Import the `reports\olap_exports\*.csv` files for ready-to-use summaries,
   or choose DirectQuery/import from the warehouse schema. Connection support
   and credentials depend on the local Power BI/driver installation.
3. For detailed event analysis, select `earthquake_dw.fact_seismic_event` and
   relate it to `dim_date`, `dim_time`, `dim_region`, `dim_location`,
   `dim_magnitude_band`, `dim_depth_band`, `dim_event_type`,
   `dim_magnitude_type`, and the three role-playing catalog-source keys.
   The event fact is one event per USGS ID; use `SUM(event_count)` or row
   count for event totals.
4. For daily regional visuals, use
   `earthquake_dw.fact_region_daily_seismicity` with `dim_region` and
   `dim_date`. Do not relate it to the event fact as a normal one-to-many
   detail table or combine its counts with event-level counts in one measure.
5. Average magnitude/depth across multiple daily groups from the additive
   sum/count fields (`magnitude_sum / magnitude_valid_count`,
   `depth_sum_km / depth_valid_count`), never by averaging daily averages
   without weights.
6. The optional views `vw_seismic_event` and `vw_region_daily_seismicity`
   provide readable labels. They are convenience surfaces, not replacements
   for understanding each fact's grain.

The Power BI Desktop executable is present at the standard local install path,
but Power BI Desktop, its PostgreSQL connector, authentication, and refresh
behavior have not been exercised for this project. Confirm them when building
the dashboard.
