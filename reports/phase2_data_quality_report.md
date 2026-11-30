# Phase 2 data profiling and quality report

Generated (UTC): `2026-10-28T16:27:53Z`

## Dataset overview

- Raw source: `C:\Users\Nachiket\OneDrive\Desktop\Earthquake-Analytics\data\raw\usgs_earthquakes_2024_2025_m4_5.csv`
- Raw SHA-256: `c4f8aee3c6edec68c43b35acdd1047bd156092e99f320675ec8f377dae0115ae`
- Rows: **14,957**
- Columns: **22**
- Event IDs unique: **14,957 / 14,957**
- Exact duplicate rows: **0**
- Duplicate event-ID rows: **0**
- Event-time range: `2024-01-01T00:37:09.096000Z` to `2025-12-31T23:04:28.213000Z`
- Magnitude range: `4.5` to `8.8`
- Expected extraction window: `2024-01-01T00:00:00Z` through `2025-12-31T23:59:59.999Z`; minimum magnitude `4.5`
- Stated extraction date/magnitude filters satisfied: **True**
- Phase 1 metadata row count / columns match: **True / True**
- Phase 1 extraction timestamp (UTC): `2026-10-28T16:16:43Z`

CSV stores values as text; the following data types are inferred from the values and field meanings, not embedded in the file.

| Column | Observed/inferred type |
| --- | --- |
| `time` | UTC timestamp |
| `latitude` | number |
| `longitude` | number |
| `depth` | number |
| `mag` | number |
| `magType` | categorical/text |
| `nst` | integer |
| `gap` | number |
| `dmin` | number |
| `rms` | number |
| `net` | categorical/text |
| `id` | categorical/text |
| `updated` | UTC timestamp |
| `place` | categorical/text |
| `type` | categorical/text |
| `horizontalError` | number |
| `depthError` | number |
| `magError` | number |
| `magNst` | integer |
| `status` | categorical/text |
| `locationSource` | categorical/text |
| `magSource` | categorical/text |

## Missing values

| Column | Missing count | Percent of rows |
| --- | --- | --- |
| `nst` | 54 | 0.3610% |
| `gap` | 57 | 0.3811% |
| `dmin` | 57 | 0.3811% |
| `horizontalError` | 57 | 0.3811% |
| `magError` | 78 | 0.5215% |
| `magNst` | 58 | 0.3878% |

Missing optional measurements remain blank in the cleaned output. No values were imputed.

## Numeric profile and validity checks

| Field | Valid | Missing | Invalid nonblank | Minimum | Maximum |
| --- | --- | --- | --- | --- | --- |
| `latitude` | 14957 | 0 | 0 | -73.2204 | 87.0815 |
| `longitude` | 14957 | 0 | 0 | -179.9944 | 179.9984 |
| `depth` | 14957 | 0 | 0 | 0.0 | 669.556 |
| `mag` | 14957 | 0 | 0 | 4.5 | 8.8 |
| `nst` | 14903 | 54 | 0 | 0.0 | 619.0 |
| `gap` | 14900 | 57 | 0 | 9.0 | 277.0 |
| `dmin` | 14900 | 57 | 0 | 0.0 | 62.558 |
| `rms` | 14957 | 0 | 0 | 0.0 | 1.74 |
| `horizontalError` | 14900 | 57 | 0 | 0.0 | 26.16 |
| `depthError` | 14957 | 0 | 0 | 0.0 | 32.57 |
| `magError` | 14879 | 78 | 0 | 0.0 | 0.389 |
| `magNst` | 14899 | 58 | 0 | 0.0 | 1027.0 |

- Invalid/out-of-bounds coordinates: 0
- Invalid depth bounds (<0 or >700 km): 0
- Timestamp parsing failures (`time` / `updated`): 0
- Filter violations: `{"magnitude_below_threshold": 0, "magnitude_missing_or_invalid": 0, "timestamp_after_end": 0, "timestamp_before_start": 0, "timestamp_missing_or_invalid": 0}`

## Categorical distributions

- **magType** (8 distinct): `mb` (11890, 79.49%), `mww` (2646, 17.69%), `mwr` (345, 2.31%), `ml` (39, 0.26%), `mw` (22, 0.15%), `mwb` (10, 0.07%), `md` (4, 0.03%), `ms_vx` (1, 0.01%)
- **net** (10 distinct): `us` (14845, 99.25%), `ak` (59, 0.39%), `pr` (13, 0.09%), `ci` (13, 0.09%), `nc` (10, 0.07%), `tx` (10, 0.07%), `hv` (3, 0.02%), `nn` (2, 0.01%), `ok` (1, 0.01%), `uw` (1, 0.01%)
- **id** (14957 distinct): `us6000m0w6` (1, 0.01%), `us6000m0wc` (1, 0.01%), `us6000m0wm` (1, 0.01%), `us6000m0x6` (1, 0.01%), `us6000m0x8` (1, 0.01%), `us6000m0x9` (1, 0.01%), `us6000m0xj` (1, 0.01%), `us6000m0xl` (1, 0.01%), `us6000m0xm` (1, 0.01%), `us6000m34g` (1, 0.01%)
- **place** (9721 distinct): `South Sandwich Islands region` (389, 2.60%), `south of the Fiji Islands` (264, 1.77%), `Kermadec Islands region` (226, 1.51%), `Mid-Indian Ridge` (167, 1.12%), `central Mid-Atlantic Ridge` (156, 1.04%), `south of the Kermadec Islands` (139, 0.93%), `southern Mid-Atlantic Ridge` (134, 0.90%), `Volcano Islands, Japan region` (116, 0.78%), `Fiji region` (114, 0.76%), `Kermadec Islands, New Zealand` (114, 0.76%)
- **type** (2 distinct): `earthquake` (14955, 99.99%), `landslide` (2, 0.01%)
- **status** (1 distinct): `reviewed` (14957, 100.00%)
- **locationSource** (11 distinct): `us` (14843, 99.24%), `ak` (59, 0.39%), `pr` (13, 0.09%), `ci` (13, 0.09%), `nc` (10, 0.07%), `tx` (10, 0.07%), `hv` (3, 0.02%), `nn` (2, 0.01%), `spec` (2, 0.01%), `ok` (1, 0.01%)
- **magSource** (10 distinct): `us` (14845, 99.25%), `ak` (58, 0.39%), `pr` (13, 0.09%), `ci` (13, 0.09%), `nc` (10, 0.07%), `tx` (10, 0.07%), `hv` (3, 0.02%), `guc` (2, 0.01%), `nn` (2, 0.01%), `uw` (1, 0.01%)

## Unusual but retained records

These categories are unusual or noteworthy, not automatically invalid. Counts are independent and may overlap.
- **deep_events_over_300_km**: 600. Unusual deep events. Values through 700 km are physically plausible and retained. Sample IDs: `us6000m0w6, us6000m0wc, us6000m0x8, us6000m1kd, us6000m1mb, us6000m1sh, us6000m1vd, us6000m1vr, us6000m21v, us6000m2w6, us6000m35e, us6000m37d, us6000m3d1, us6000m3fa, us6000m3kc, us6000m3ld, us6000m3le, us6000m3lk, us6000m3wz, us6000m4c1`
- **magnitude_7_or_greater**: 26. Large but valid earthquakes; not data errors. Sample IDs: `us6000m0xl, us7000lsze, us7000m9g4, us6000n8tq, us7000myfa, us7000n05d, us6000nith, us7000n7n8, nc75095651, us7000nzf3, us6000pi9w, us7000pcdl, us7000pn9s, us7000pntq, us7000pwkn, us7000qd1y, us7000qdyl, us6000qvsf, us6000qw60, us6000r2xq`
- **non_earthquake_event_types**: 2. Catalog event types other than 'earthquake'; inspect the type before excluding them. Sample IDs: `us6000qu4q (landslide), ak025a7d7cil (landslide)`

## Cleaning decisions and record counts

- Input records: **14,957**
- Output records: **14,957**
- Excluded records: **0**

| Rule/issue | Decision and reason | Affected records |
| --- | --- | --- |
| `below_extraction_magnitude_threshold` | Exclude record: Magnitude is below the Phase 1 minimum magnitude filter. | 0 (0.0000%) |
| `duplicate_complete_row` | Exclude duplicate row: The complete source row is an exact repeat. | 0 (0.0000%) |
| `duplicate_event_id` | Exclude later duplicate: Keep the first source row for each event ID. | 0 (0.0000%) |
| `invalid_depth_bounds` | Exclude record: Depth is outside the project validity interval 0-700 km. | 0 (0.0000%) |
| `invalid_latitude` | Exclude record: `latitude` is outside valid global coordinate bounds. | 0 (0.0000%) |
| `invalid_longitude` | Exclude record: `longitude` is outside valid global coordinate bounds. | 0 (0.0000%) |
| `invalid_numeric_depth` | Exclude record: Nonblank `depth` is not a finite number. | 0 (0.0000%) |
| `invalid_numeric_depthError` | Retain and mark Review: Optional `depthError` is not a finite number; preserve its source value. | 0 (0.0000%) |
| `invalid_numeric_dmin` | Retain and mark Review: Optional `dmin` is not a finite number; preserve its source value. | 0 (0.0000%) |
| `invalid_numeric_gap` | Retain and mark Review: Optional `gap` is not a finite number; preserve its source value. | 0 (0.0000%) |
| `invalid_numeric_horizontalError` | Retain and mark Review: Optional `horizontalError` is not a finite number; preserve its source value. | 0 (0.0000%) |
| `invalid_numeric_latitude` | Exclude record: Nonblank `latitude` is not a finite number. | 0 (0.0000%) |
| `invalid_numeric_longitude` | Exclude record: Nonblank `longitude` is not a finite number. | 0 (0.0000%) |
| `invalid_numeric_mag` | Exclude record: Nonblank `mag` is not a finite number. | 0 (0.0000%) |
| `invalid_numeric_magError` | Retain and mark Review: Optional `magError` is not a finite number; preserve its source value. | 0 (0.0000%) |
| `invalid_numeric_magNst` | Retain and mark Review: Optional `magNst` is not a finite number; preserve its source value. | 0 (0.0000%) |
| `invalid_numeric_nst` | Retain and mark Review: Optional `nst` is not a finite number; preserve its source value. | 0 (0.0000%) |
| `invalid_numeric_rms` | Retain and mark Review: Optional `rms` is not a finite number; preserve its source value. | 0 (0.0000%) |
| `invalid_time` | Exclude record: The required event origin timestamp cannot be parsed. | 0 (0.0000%) |
| `invalid_timestamp_updated` | Retain and mark Review: Optional `updated` timestamp cannot be parsed. | 0 (0.0000%) |
| `missing_optional_value:depthError` | Retain blank; do not impute: Optional source field `depthError` is absent. | 0 (0.0000%) |
| `missing_optional_value:dmin` | Retain blank; do not impute: Optional source field `dmin` is absent. | 57 (0.3811%) |
| `missing_optional_value:gap` | Retain blank; do not impute: Optional source field `gap` is absent. | 57 (0.3811%) |
| `missing_optional_value:horizontalError` | Retain blank; do not impute: Optional source field `horizontalError` is absent. | 57 (0.3811%) |
| `missing_optional_value:locationSource` | Retain blank; do not impute: Optional source field `locationSource` is absent. | 0 (0.0000%) |
| `missing_optional_value:magError` | Retain blank; do not impute: Optional source field `magError` is absent. | 78 (0.5215%) |
| `missing_optional_value:magNst` | Retain blank; do not impute: Optional source field `magNst` is absent. | 58 (0.3878%) |
| `missing_optional_value:magSource` | Retain blank; do not impute: Optional source field `magSource` is absent. | 0 (0.0000%) |
| `missing_optional_value:magType` | Retain blank; do not impute: Optional source field `magType` is absent. | 0 (0.0000%) |
| `missing_optional_value:net` | Retain blank; do not impute: Optional source field `net` is absent. | 0 (0.0000%) |
| `missing_optional_value:nst` | Retain blank; do not impute: Optional source field `nst` is absent. | 54 (0.3610%) |
| `missing_optional_value:place` | Retain blank; do not impute: Optional source field `place` is absent. | 0 (0.0000%) |
| `missing_optional_value:rms` | Retain blank; do not impute: Optional source field `rms` is absent. | 0 (0.0000%) |
| `missing_optional_value:status` | Retain blank; do not impute: Optional source field `status` is absent. | 0 (0.0000%) |
| `missing_optional_value:type` | Retain blank; do not impute: Optional source field `type` is absent. | 0 (0.0000%) |
| `missing_optional_value:updated` | Retain blank; do not impute: Optional source field `updated` is absent. | 0 (0.0000%) |
| `missing_required_depth` | Exclude record: Required field `depth` is blank. | 0 (0.0000%) |
| `missing_required_id` | Exclude record: Required field `id` is blank. | 0 (0.0000%) |
| `missing_required_latitude` | Exclude record: Required field `latitude` is blank. | 0 (0.0000%) |
| `missing_required_longitude` | Exclude record: Required field `longitude` is blank. | 0 (0.0000%) |
| `missing_required_mag` | Exclude record: Required field `mag` is blank. | 0 (0.0000%) |
| `missing_required_time` | Exclude record: Required field `time` is blank. | 0 (0.0000%) |
| `outside_extraction_date_range` | Exclude record: Event origin time is outside the Phase 1 extraction date range. | 0 (0.0000%) |

A record can be affected by more than one rule, so per-rule counts can overlap. The excluded-record total is the unique number not written to the cleaned dataset.

Cleaning rules:
- Exclude records with missing/invalid required fields (`time`, `latitude`, `longitude`, `depth`, `mag`, `id`).
- Exclude invalid coordinates, depths outside 0-700 km, timestamps outside the extraction date range, and magnitudes below the stated Phase 1 threshold.
- For repeated event IDs, retain the first source row and exclude later rows. Exact duplicate rows are counted as a separate issue.
- Retain optional-field blanks without imputation. Optional numeric or `updated` parse problems are retained and marked `Review`.
- Retain high magnitudes, deep events up to 700 km, and other catalog event types as potentially valid records.

## Derived attributes and project assumptions

Year, Month, and Hour use the UTC event origin timestamp. DepthBand, MagnitudeBand, IsShallow, IsStrongEvent, IsSignificantEvent, DayNightBand, RegionGroup, and QualityBand use the explicit rules recorded in the machine-readable report under `assumptions`.

- `IsStrongEvent`: magnitude >= 6.0 (project assumption).
- `IsSignificantEvent`: magnitude >= 7.0; this is a project magnitude proxy, not the USGS significance score.
- `RegionGroup` is a coarse coordinate-based hemisphere/polar label, not a tectonic plate or official region.
- `TsunamiFlag` was not created because no tsunami field exists in the Phase 1 CSV.

Derived attribute distributions (count and percent of cleaned rows):

- **Year**: 2024=6397 (42.77%), 2025=8560 (57.23%)
- **Month**: 1=1278 (8.54%), 2=1079 (7.21%), 3=1048 (7.01%), 4=1305 (8.72%), 5=1141 (7.63%), 6=1060 (7.09%), 7=1796 (12.01%), 8=1434 (9.59%), 9=1282 (8.57%), 10=1278 (8.54%), 11=1109 (7.41%), 12=1147 (7.67%)
- **Hour**: 0=645 (4.31%), 1=681 (4.55%), 2=619 (4.14%), 3=643 (4.30%), 4=640 (4.28%), 5=680 (4.55%), 6=524 (3.50%), 7=649 (4.34%), 8=647 (4.33%), 9=686 (4.59%), 10=595 (3.98%), 11=626 (4.19%)
- **DepthBand**: Deep (>300 km)=600 (4.01%), Intermediate (70-300 km)=2568 (17.17%), Shallow (<70 km)=11789 (78.82%)
- **MagnitudeBand**: Great (>=8.0)=1 (0.01%), Light (4.5-<5.0)=11320 (75.68%), Major (7.0-<8.0)=25 (0.17%), Moderate (5.0-<6.0)=3393 (22.68%), Strong (6.0-<7.0)=218 (1.46%)
- **RegionGroup**: Antarctic/Southern Ocean=188 (1.26%), Arctic=151 (1.01%), Eastern Hemisphere=9985 (66.76%), Western Hemisphere=4633 (30.98%)
- **IsShallow**: false=3168 (21.18%), true=11789 (78.82%)
- **IsStrongEvent**: false=14713 (98.37%), true=244 (1.63%)
- **IsSignificantEvent**: false=14931 (99.83%), true=26 (0.17%)
- **DayNightBand**: Day (06:00-17:59 UTC)=7412 (49.56%), Night (18:00-05:59 UTC)=7545 (50.44%)
- **QualityBand**: Good=14876 (99.46%), Incomplete=81 (0.54%)

## EDA charts

- [magnitude_distribution.svg](figures/magnitude_distribution.svg)
- [events_over_time.svg](figures/events_over_time.svg)
- [depth_distribution.svg](figures/depth_distribution.svg)
- [global_epicenter_pattern.svg](figures/global_epicenter_pattern.svg)

The geographic chart bins events into 10° latitude/longitude cells and uses logarithmic color scaling. These plots describe this extracted catalog; they do not establish causal or predictive findings.

## Limitations

- The source catalog can be revised after extraction.
- CSV fields are text; inferred types in this report are based on field semantics and parseability.
- `RegionGroup` and event significance are project-defined summaries.
- Event magnitude is not a direct measure of local damage; this phase performs descriptive analysis only.
