# Phase 1 dataset source

## Official source

This project uses the USGS Earthquake Hazards Program [FDSN Event Web
Service (ComCat)](https://earthquake.usgs.gov/fdsnws/event/1/). The service
provides an official event query endpoint and supports CSV output, event-time
ordering, and offset pagination.

## Filters

The Phase 1 extraction requests:

- Event origin time from `2024-01-01T00:00:00Z` through
  `2025-12-31T23:59:59.999Z` (UTC, inclusive).
- Minimum magnitude `4.5`.
- All geographic locations (global latitude and longitude scope).
- CSV output, ordered chronologically (`orderby=time-asc`).

## Extraction and validation

Run `src/download_usgs_data.py` using the project-local Python environment.
The script first asks the USGS count endpoint for the expected number of
matching events. It then requests CSV pages with `limit` and `offset`, compares
the downloaded row count with the reported total, and checks column headers,
row widths, timestamps, order, coordinates, magnitude threshold, and event IDs.
Retries are used for transient HTTP errors, timeouts, and incomplete responses.
The CSV and its metadata JSON are written under `data/raw` only after
validation succeeds.

The metadata records the actual row count and columns, request URLs and
filters, extraction timestamps in UTC, geographic scope, page limit, and
whether pagination or the API page limit was encountered. The original source
field values are preserved; Phase 1 does not clean, impute, remove duplicates,
or otherwise transform records. CSV quoting and line endings may be
normalized while pages are combined.

## Limitations

- USGS is an evolving catalog. Counts and event details may change after this
  extraction if the catalog is revised. Record the generated extraction
  timestamp and metadata with any analysis.
- The API count and paginated query are separate requests, not a transactional
  snapshot. The script fails rather than reporting success if counts disagree,
  pages are incomplete, IDs repeat across pages, or data validation fails.
- Offset pagination uses chronological ordering. If the catalog changes
  during a multi-page extraction and this creates a repeated or missing
  result, count and event-ID checks are intended to expose the inconsistency;
  rerun the download if validation fails.
- USGS event properties such as magnitude type, depth, and location detail
  reflect the catalog's own reporting and revisions.
