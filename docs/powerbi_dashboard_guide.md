# Power BI three-page dashboard implementation guide

## Status and source choice

This guide describes a manual Power BI Desktop build. The warehouse was
verified read-only in `earthquake_analytics_test` (PostgreSQL 18.6). Its
current event fact contains 14,957 rows and its sparse daily fact contains
1,709 Region × UTC Date rows. Ten existing CSV exports are available under
`reports/olap_exports/`.

Use the PostgreSQL warehouse tables as the recommended dashboard model. This
preserves event detail and gives Power BI one conformed date and region
dimension for both facts. Do not mix the event fact with pre-aggregated CSVs
for the same visual.

The existing export files are a supported flat-file alternative for an
offline/simple summary report:

- `annual_trends.csv` and `monthly_trends.csv`
- `region_daily_counts.csv` and `region_month_summary.csv`
- `magnitude_distribution.csv` and `depth_distribution.csv`
- `event_type_summary.csv`
- `annual_region_pivot.csv`
- `date_drilldown_rollup.csv`
- `event_dice_summary.csv`

Their actual headers and grains are recorded in
[`sql/OLAP_README.md`](../sql/OLAP_README.md). Different CSVs are already
aggregated at different grains, so importing all of them as related
dimensions/facts will not create the same flexible semantic model. Avoid
adding `data/processed/usgs_earthquakes_cleaned.csv` to this model; that is a
separate source-level file, not a warehouse dimension.

## Connect to PostgreSQL

1. In Power BI Desktop choose **Get data → PostgreSQL database**.
2. Enter server `localhost:5432` and database `earthquake_analytics_test`.
   Do not select or connect to a different database.
3. Use **Import** mode for this snapshot-sized dashboard. Choose DirectQuery
   only if live-query behavior is specifically needed and verified locally.
4. In Navigator, select the `earthquake_dw` tables listed below. Avoid
   selecting `etl_batch_audit` or `event_change_history` as dashboard facts.
   The two views may be used for a simple report but do not expose all fields
   needed for the specified model and measures.
5. Authenticate using the locally configured PostgreSQL account. Store
   credentials only in Power BI's local data-source credential store; never
   in this repository, DAX, screenshots, or shared PBIX documentation.
6. If the PostgreSQL connector, driver, server access, or authentication is
   unavailable, import the existing CSV exports instead and accept the
   filtering/grain limitations described above. Do not change the warehouse
   or source files to work around a connection failure.

The `PBIDesktop.exe` executable exists at
`C:\Program Files\Microsoft Power BI Desktop\bin\PBIDesktop.exe`, but this
guide's model and visuals were not assembled or tested in Power BI Desktop.
No `.pbix` file or screenshots are claimed.

## Semantic model: tables, grain, and relationships

Load the following tables from `earthquake_dw`.

| Table | Grain and role | Key fields for the model |
|---|---|---|
| `dim_date` | One calendar date per `date_sk` | `date_sk`, `date_value`, `calendar_year`, `calendar_month`, `day_of_month`, `calendar_quarter` |
| `dim_time` | One UTC hour per `time_sk` | `time_sk`, `hour_of_day`, `hour_label`, `day_night_band` |
| `dim_region` | One project region scheme/code | `region_sk`, `region_name`, `region_scheme`, `region_code` |
| `dim_location` | One project location business key | `location_sk`, `latitude`, `longitude`, `place` |
| `dim_magnitude_band` | One named/versioned magnitude band | `magnitude_band_sk`, `band_name`, bounds |
| `dim_depth_band` | One named/versioned depth band | `depth_band_sk`, `band_name`, bounds |
| `dim_event_type` | One event type/status business key | `event_type_sk`, `event_type`, `review_status` |
| `dim_magnitude_type` | One magnitude type code | `magnitude_type_sk`, `magnitude_type_code` |
| `dim_catalog_source` | One source code; role-play this dimension three times | `catalog_source_sk`, `source_code` |
| `fact_seismic_event` | One current row per USGS event ID | `event_sk`, `usgs_event_id`, `event_timestamp_utc`, `magnitude`, `depth_km`, `event_count`, flags, dimension keys |
| `fact_region_daily_seismicity` | One observed Region × UTC Date | `region_daily_sk`, `event_count`, threshold counts, sums/counts, min/max, `region_sk`, `date_sk` |

Create these relationships. Each is **one-to-many**, with the dimension on
the one side, and **single-direction filtering from dimension to fact**.
Keep the relationships active unless explicitly marked inactive.

| One-side table/key | Many-side table/key | Active |
|---|---|---|
| `dim_date[date_sk]` | `fact_seismic_event[date_sk]` | Yes |
| `dim_date[date_sk]` | `fact_region_daily_seismicity[date_sk]` | Yes |
| `dim_time[time_sk]` | `fact_seismic_event[time_sk]` | Yes |
| `dim_region[region_sk]` | `fact_seismic_event[region_sk]` | Yes |
| `dim_region[region_sk]` | `fact_region_daily_seismicity[region_sk]` | Yes |
| `dim_location[location_sk]` | `fact_seismic_event[location_sk]` | Yes; nullable event key is allowed |
| `dim_magnitude_band[magnitude_band_sk]` | `fact_seismic_event[magnitude_band_sk]` | Yes |
| `dim_depth_band[depth_band_sk]` | `fact_seismic_event[depth_band_sk]` | Yes |
| `dim_event_type[event_type_sk]` | `fact_seismic_event[event_type_sk]` | Yes; nullable event key is allowed |
| `dim_magnitude_type[magnitude_type_sk]` | `fact_seismic_event[magnitude_type_sk]` | Yes; nullable event key is allowed |
| `dim_catalog_source[catalog_source_sk]` | `fact_seismic_event[network_source_sk]` | Yes; role copy: Network Source |
| `dim_catalog_source[catalog_source_sk]` | `fact_seismic_event[location_source_sk]` | Yes; role copy: Location Source |
| `dim_catalog_source[catalog_source_sk]` | `fact_seismic_event[magnitude_source_sk]` | Yes; role copy: Magnitude Source |
| `dim_date[date_sk]` | `fact_seismic_event[updated_date_sk]` | No; optional role-playing Updated Date |

For the three source relationships, create three role-playing copies of
`dim_catalog_source` in Power Query (Reference/Duplicate) and rename them
`dim_network_source`, `dim_location_source`, and `dim_magnitude_source`.
Relate each copy to its matching fact key. Hide the duplicate raw source table
after creating these roles if it is not otherwise used.

`dim_date` and `dim_region` are conformed dimensions shared by both facts.
There must be **no direct relationship between the two fact tables**. Do not
enable bidirectional filtering or many-to-many relationships. The optional
Updated Date relation stays inactive to avoid ambiguous date filtering; use
the event-origin date for the normal date hierarchy.

Mark `dim_date` as the model's date table using `date_value`. Sort
`calendar_month` numerically; use `date_value` for day-level axes so dates
from different months are not grouped together by day number alone.

### Grain and aggregation rules

- Event fact: one current row per USGS event ID; `event_count` is constrained
  to 1. Use it for event-level counts and averages.
- Daily fact: one row per observed Region × UTC Date. It is sparse: missing
  region/date combinations mean no row, not a stored zero.
- For daily counts, use only the daily fact. For event counts, use only the
  event fact. Never join these facts together or add their event counts.
- Magnitude and depth are non-additive. Average event `magnitude` or
  `depth_km` directly. For a daily-fact average across multiple rows, divide
  summed measurement by summed valid count; do not average daily averages
  without weights.
- Strong >= 6, significant >= 7, and shallow < 70 km are project-defined
  filters, not USGS classifications. `dim_region` values are coarse Phase 2
  groups, not official tectonic regions.

## DAX measures

Create these measures on `fact_seismic_event`. The column names below are
from the verified warehouse schema.

```DAX
Total Events =
SUM ( 'fact_seismic_event'[event_count] )

Average Magnitude =
AVERAGE ( 'fact_seismic_event'[magnitude] )

Maximum Magnitude =
MAX ( 'fact_seismic_event'[magnitude] )

Yearly Event Count =
[Total Events]

Regional Event Count =
[Total Events]
```

`Yearly Event Count` is evaluated with
`dim_date[calendar_year]` on the visual axis. `Regional Event Count` is
evaluated with `dim_region[region_name]` on the axis. These aliases make the
intended use explicit; the shared base measure retains the surrounding
dimension filters.

For the daily page, create separate measures on
`fact_region_daily_seismicity`; never substitute these into an event-level
visual:

```DAX
Daily Regional Events =
SUM ( 'fact_region_daily_seismicity'[event_count] )

Daily Average Magnitude =
DIVIDE (
    SUM ( 'fact_region_daily_seismicity'[magnitude_sum] ),
    SUM ( 'fact_region_daily_seismicity'[magnitude_valid_count] )
)
```

Format `Average Magnitude`, `Maximum Magnitude`, and `Daily Average Magnitude`
as decimal numbers (for example 2–3 decimal places). Format event measures as
whole numbers. Do not use `COUNTROWS` on the daily fact as an event count:
that counts region-date groups, not events.

## Three-page report specification

Use a 16:9 canvas. Keep titles, slicers, and measures consistent across
pages. Every visual should show its unit/grain in its title or subtitle, and
tooltips should include the relevant count and magnitude statistic.

### Page 1 — Global overview

**Purpose:** snapshot-level headline measures and annual/monthly trend.

| Placement | Visual | Fields and measures | Title / tooltip |
|---|---|---|---|
| Top row | Three cards | `[Total Events]`, `[Average Magnitude]`, `[Maximum Magnitude]` | “Events in selected filters”, “Average magnitude”, “Maximum magnitude”; tooltip includes selected year and region |
| Center, wide | Line chart | X: `dim_date[calendar_year]` then `calendar_month` hierarchy; Y: `[Total Events]` | “Monthly event trend (UTC)”; tooltip: `[Total Events]`, `[Average Magnitude]`, `[Maximum Magnitude]` |
| Lower left | Clustered column | X: `dim_date[calendar_year]`; Y: `[Yearly Event Count]` | “Events by UTC year”; tooltip: average and maximum magnitude |
| Lower right | Bar chart | Y: `dim_region[region_name]`; X: `[Regional Event Count]` | “Events by project region”; tooltip: `[Average Magnitude]`, `[Maximum Magnitude]` |
| Left or top filter rail | Slicers | `dim_date[calendar_year]`, `dim_region[region_name]`, `dim_event_type[event_type]` | Single/multi-select as appropriate; sync year and region slicers across pages |

### Page 2 — Time and regional activity

**Purpose:** daily aggregates and year/month/day drill-down with regional
context.

| Placement | Visual | Fields and measures | Title / tooltip |
|---|---|---|---|
| Top row | Cards | `[Daily Regional Events]`, `[Daily Average Magnitude]` | “Daily-fact event total” and “Daily-fact weighted average magnitude”; do not add the daily total to event-fact totals |
| Center, wide | Line chart | X: `dim_date[calendar_year]` → `calendar_month` → `date_value`; Y: `[Daily Regional Events]`; legend: `dim_region[region_name]` | “Daily events by region (UTC)”; tooltip includes date, region, event count, `[Daily Average Magnitude]` |
| Lower left | Stacked column | X: `dim_date[calendar_year]`; legend: `dim_region[region_name]`; Y: `[Regional Event Count]` | “Event-fact counts by year and project region” |
| Lower right | Matrix | Rows: `dim_region[region_name]`; columns: `dim_date[calendar_year]`; values: `[Regional Event Count]` | “Region × year event counts”; use conditional formatting on counts |
| Filter rail | Slicers | `dim_date[calendar_year]`, `dim_region[region_name]`, `dim_date[calendar_month]` | Sync year and region with Page 1; keep month slicer local if it would obscure year-level comparisons |

For the daily line chart, build a custom hierarchy from `calendar_year`,
`calendar_month`, and `date_value`. Enable drill-down and expand controls.
Use **Date** (not automatic date hierarchy) for `date_value`. Year/month
fields from `dim_date` filter both facts; on a daily-fact visual the measure
must remain `[Daily Regional Events]`.

### Page 3 — Magnitude, depth, and event type

**Purpose:** compare severity distributions and event classes without implying
prediction or causation.

| Placement | Visual | Fields and measures | Title / tooltip |
|---|---|---|---|
| Top row | Cards | `[Total Events]`, `[Average Magnitude]`, `[Maximum Magnitude]` | “Events in selection”, “Average magnitude”, “Maximum magnitude” |
| Upper left | 100% stacked bar | Y: `dim_magnitude_band[band_name]`; X: `[Total Events]`; legend: `dim_date[calendar_year]` | “Magnitude-band distribution by year”; tooltip: event count, average and maximum magnitude |
| Upper right | Stacked column | X: `dim_depth_band[band_name]`; Y: `[Total Events]`; legend: `dim_date[calendar_year]` | “Depth-band event counts”; include band definitions in subtitle/tooltips |
| Lower left | Bar chart | Y: `dim_event_type[event_type]`; X: `[Total Events]`; legend: year if useful | “Event types in selected snapshot”; tooltip: `[Average Magnitude]`, `[Maximum Magnitude]` |
| Lower right | Scatter (optional) | X: `fact_seismic_event[magnitude]`; Y: `fact_seismic_event[depth_km]`; details: `fact_seismic_event[usgs_event_id]`; legend: `dim_event_type[event_type]` | “Magnitude vs depth (individual catalog events)”; tooltip: event ID, UTC timestamp, region, magnitude, depth |
| Filter rail | Slicers | Year, region, magnitude band, depth band, event type | Use dimension columns; label project-defined band thresholds clearly |

If the scatter plot is cluttered or slow, replace it with a table of event
details and apply explicit filters. Do not interpret magnitude-depth
association as prediction.

## Refresh and validation checklist

For the initial local build, use **Import** mode. Refresh imports after the
warehouse is updated; a PBIX on another machine will interpret `localhost`
as that machine, not the database host. Configure refresh credentials through
Power BI's local data-source settings or an approved gateway. Do not put
secrets in this project.

Before publishing or presenting:

1. Reconnect to server `localhost:5432`, database
   `earthquake_analytics_test`; verify the database selection in the source
   settings.
2. Run `sql/41_validate_olap.sql` from PowerShell as described in
   [`sql/OLAP_README.md`](../sql/OLAP_README.md). Stop if it fails.
3. Refresh the model and verify `fact_seismic_event` has 14,957 rows and
   14,957 distinct `usgs_event_id` values; do not count the daily fact as
   event rows.
4. Compare `[Total Events]` with **14,957** overall and with
   `dim_date[calendar_year]` rows **2024 = 6,397**, **2025 = 8,560**.
5. Compare `[Daily Regional Events]` with **14,957** overall. The daily fact
   has **1,709** rows, but those are region-date groups, not event counts.
6. Compare page-level region totals with SQL's annual region pivot:
   2024: Eastern Hemisphere 3,933; Western Hemisphere 2,347; Arctic 49;
   Antarctic/Southern Ocean 68. 2025: Eastern Hemisphere 6,052;
   Western Hemisphere 2,286; Arctic 102; Antarctic/Southern Ocean 120.
7. Drill from year to month to day and check that child counts roll up to
   their parent totals. Date filters must use `dim_date`, and the daily page
   must use the daily fact measure.
8. Select a region and year and verify that both facts respond through the
   shared dimensions without a direct fact-to-fact relationship.
9. Confirm blank optional dimensions do not suppress event rows; the
   `dim_location`, event type, magnitude type, and source keys may be NULL on
   some events.
10. Record the refresh time and validation outcome in the dashboard handoff.
    SQL comparison targets are the verified warehouse snapshot, not
    permanent values for future USGS refreshes.

These are expected comparison values from the executed SQL reconciliation
and OLAP validation, not claims that a Power BI report has already been
validated.
