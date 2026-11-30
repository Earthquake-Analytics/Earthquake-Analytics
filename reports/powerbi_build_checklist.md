# Power BI build and validation checklist

Use this checklist with the detailed
[dashboard implementation guide](../docs/powerbi_dashboard_guide.md). This is
a manual Power BI Desktop task; no `.pbix`, visuals, or screenshots are
created by this checklist.

## Build

- [ ] Open Power BI Desktop → **Get data** → **PostgreSQL database**.
- [ ] Server: `localhost:5432`; database: `earthquake_analytics_test`.
- [ ] Use local Power BI credential storage. Never put passwords in the
      project, DAX, scripts, screenshots, or shared PBIX documentation.
- [ ] Prefer **Import** for this snapshot.
- [ ] Load `dim_date`, `dim_time`, `dim_region`, `dim_location`,
      `dim_magnitude_band`, `dim_depth_band`, `dim_event_type`,
      `dim_magnitude_type`, `dim_catalog_source`,
      `fact_seismic_event`, and `fact_region_daily_seismicity` from
      `earthquake_dw`.
- [ ] Create one-to-many, single-direction relationships from dimensions to
      facts exactly as listed in the implementation guide. Use role-playing
      copies of `dim_catalog_source` for network, location, and magnitude
      source. Keep Updated Date inactive. Do not relate the facts directly.
- [ ] Add the five event-fact measures (`Total Events`, `Average Magnitude`,
      `Maximum Magnitude`, `Yearly Event Count`, `Regional Event Count`) and
      the separate daily-fact measures (`Daily Regional Events`,
      `Daily Average Magnitude`) from the guide.
- [ ] Build three pages from the guide: **Global Overview**; **Time and
      Regional Activity**; **Magnitude, Depth, and Event Type**. Apply the
      specified visual fields, titles, tooltips, slicers, and page layout.
- [ ] Enable the Year → Month → Date drill-down on the UTC date hierarchy.
      Keep daily-fact measures on daily-fact visuals and event-fact measures
      on event-fact visuals. Never add counts from the two facts together.
- [ ] Save the completed report as a `.pbix` in the intended local location.
      Record the refresh time and validation outcome; do not include
      credentials in the handoff.

## Read-only SQL validation

From the project root in PowerShell, run only the existing read-only
validation script (do not run warehouse load, staging, or export scripts):

```powershell
$psql = 'C:\Program Files\PostgreSQL\18\bin\psql.exe'
& $psql -X -w -U postgres -h localhost -p 5432 -d earthquake_analytics_test -v ON_ERROR_STOP=1 -f sql\41_validate_olap.sql
if ($LASTEXITCODE -ne 0) { throw "Warehouse validation failed: $LASTEXITCODE" }
```

The script itself rejects any database other than `earthquake_analytics_test`.
`-w` prevents a password prompt; it does not save or supply credentials.
Authentication must already be configured locally.

## Compare Power BI with verified SQL references

After refresh, use unfiltered cards/tables first, then test slicers and
drill-down. All values below are snapshot-specific expectations, not
permanent targets for later source revisions.

| Check | Expected |
|---|---:|
| `fact_seismic_event` rows | 14,957 |
| Distinct event IDs | 14,957 |
| Event-fact total events | 14,957 |
| `fact_region_daily_seismicity` rows (groups, not events) | 1,709 |
| Daily-fact sum of `event_count` | 14,957 |
| Region × UTC Date measure mismatches | 0 |
| Unresolved required event dimension keys | 0 |
| 2024 event count | 6,397 |
| 2025 event count | 8,560 |

Compare the region-by-year visual with SQL's verified annual pivot:

| UTC year | Eastern Hemisphere | Western Hemisphere | Arctic | Antarctic/Southern Ocean | Total |
|---|---:|---:|---:|---:|---:|
| 2024 | 3,933 | 2,347 | 49 | 68 | 6,397 |
| 2025 | 6,052 | 2,286 | 102 | 120 | 8,560 |

- [ ] Run `41_validate_olap.sql`; retain its actual PASS output or error.
- [ ] Compare Power BI unfiltered event and year counts with the table above.
- [ ] Compare daily-fact event sum and group-row count separately; do not use
      daily rows as event count.
- [ ] Compare each region/year value to the pivot table, not just its grand
      total.
- [ ] Drill year → month → date and confirm child event counts roll up to
      their parent. Confirm region/year slicers filter both facts through
      the shared dimensions.
- [ ] If any value differs, record the filter state and visual measure,
      refresh the model, rerun the SQL validation, and investigate before
      presenting. Do not change SQL or warehouse records to force a match.
- [ ] Confirm and document the Power BI connector/authentication/refresh
      behavior on the local machine. PostgreSQL server `localhost` on another
      machine refers to that other machine.
