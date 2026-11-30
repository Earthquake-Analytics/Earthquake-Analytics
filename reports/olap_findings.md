# OLAP findings: 2024–2025 USGS event snapshot

## Scope and method

These findings come from executing the OLAP queries against
`earthquake_analytics_test` on PostgreSQL 18.6. The current warehouse event
fact contains one row per USGS event ID for the UTC period 2024-01-01 through
2025-12-31, with the original extraction minimum magnitude of 4.5. The query
and export definitions are in `sql/40_olap_analytics.sql` and
`sql/42_export_powerbi.sql`; the corresponding Power BI CSVs are in
`reports/olap_exports/`.

The year-over-year comparisons describe this filtered catalog snapshot only.
They do not establish causal explanations, estimate all earthquakes, or
predict future seismic activity. Region names are the project-defined coarse
Phase 2 groupings, not official tectonic zones. Magnitude/depth bands and the
strong (>=6), significant (>=7), and shallow (<70 km) flags are project
definitions.

## Observed results

- The event fact returned **6,397 events in 2024** and **8,560 in 2025**,
  a difference of 2,163 events (33.8% relative to 2024). Average magnitude
  was 4.7931 and 4.8101, respectively. Maximum magnitude was 7.5 in 2024 and
  8.8 in 2025.
- Project-defined strong-event counts were 99 in 2024 and 145 in 2025;
  significant-event counts were 10 and 16. These are counts in the filtered
  dataset, not rate or risk estimates.
- **July 2025** was the highest-count month (1,322); **August 2024** was the
  lowest (450). The observed monthly range does not by itself explain why
  activity varied.
- The Eastern Hemisphere group had the largest yearly count in both years:
  3,933 in 2024 and 6,052 in 2025. Western Hemisphere counts were 2,347 and
  2,286; Arctic counts 49 and 102; Antarctic/Southern Ocean counts 68 and
  120.
- Events in the Light (4.5-<5.0) magnitude band made up 76.44% of the 2024
  events and 75.12% of the 2025 events. The 2025 snapshot includes one event
  in the Great (>=8.0) band; the annual maximum was 8.8.
- The project-defined shallow band contained 4,843 events (75.71%) in 2024
  and 6,946 (81.14%) in 2025. The deep (>300 km) band contained 314 and 286.
- The event-type output contains 14,955 earthquake events and two landslides
  across the full period; both landslide records occur in 2025.
- The largest single Region × UTC Date cell was Eastern Hemisphere on
  2025-07-30, with 416 events. The daily export has 1,709 observed region-date
  rows; unobserved combinations are sparse and are not represented as zero
  rows in the warehouse.

## Validation and limitations

The repeatable `sql/41_validate_olap.sql` check passed: batch 1 was
`succeeded`; 14,957 event rows had 14,957 distinct IDs; the UTC range was
2024-01-01 through 2025-12-31; the magnitude range was 4.5 through 8.8; and
the 2024/2025 counts were 6,397/8,560. It also checked all 1,709 daily
Region × UTC Date groups and measures against independent event-fact
aggregations: **0 mismatches**. Daily event counts sum to 14,957, and no
required dimension keys were unresolved.

All ten export CSVs were generated and locally checked for headers and row
counts. Their row counts are: annual trends 2, monthly trends 24, regional
daily 1,709, regional monthly 96, magnitude distribution 9, depth
distribution 6, event type 3, date drill-down/roll-up 757, annual region
pivot 2, and event dice summary 60. The dice result counts sum to 14,957.

This is a fixed 2024–2025 extract with a minimum magnitude filter, so it is
not a complete census of smaller events and is not suitable for inferring
long-term seismic rates. USGS may revise catalog records. The project region
classification and chosen magnitude/depth bands are analytical conveniences,
not geophysical classifications. The Power BI connector and dashboard have
not been installed or tested.
