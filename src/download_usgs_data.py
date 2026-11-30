"""Download and validate the raw USGS earthquake catalog as CSV."""

from __future__ import annotations

import csv
import http.client
import io
import json
import math
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


API_ROOT = "https://earthquake.usgs.gov/fdsnws/event/1"
QUERY_URL = f"{API_ROOT}/query"
COUNT_URL = f"{API_ROOT}/count"
START_TIME = "2024-01-01T00:00:00Z"
END_TIME = "2025-12-31T23:59:59.999Z"
MIN_MAGNITUDE = 4.5
REQUESTED_PAGE_LIMIT = 20_000
TIMEOUT_SECONDS = 60
MAX_ATTEMPTS = 5
RETRYABLE_HTTP_STATUSES = {408, 429, 500, 502, 503, 504}
REQUIRED_COLUMNS = {"time", "latitude", "longitude", "depth", "mag", "id"}
OUTPUT_PATH = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "raw"
    / "usgs_earthquakes_2024_2025_m4_5.csv"
)


class ExtractionError(Exception):
    """Raised when a complete, validated extraction cannot be produced."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace(
        "+00:00", "Z"
    )


def _build_url(base_url: str, params: dict[str, str | int | float]) -> str:
    return f"{base_url}?{urllib.parse.urlencode(params)}"


def _request_bytes(url: str) -> bytes:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Earthquake-Analytics-Phase1/1.0"},
    )
    last_error: Exception | None = None

    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
                body = response.read()
                content_length = response.headers.get("Content-Length")
                if content_length is not None and len(body) != int(content_length):
                    raise http.client.IncompleteRead(body, int(content_length))
                return body
        except urllib.error.HTTPError as error:
            last_error = error
            if error.code not in RETRYABLE_HTTP_STATUSES:
                detail = error.read().decode("utf-8", errors="replace")[:500]
                raise ExtractionError(
                    f"USGS returned HTTP {error.code} for {url}: {detail}"
                ) from error
            retry_after = error.headers.get("Retry-After")
            delay = _retry_delay(attempt, retry_after)
        except (
            urllib.error.URLError,
            TimeoutError,
            socket.timeout,
            http.client.IncompleteRead,
            OSError,
        ) as error:
            last_error = error
            delay = _retry_delay(attempt, None)

        if attempt < MAX_ATTEMPTS:
            print(
                f"Request attempt {attempt}/{MAX_ATTEMPTS} failed; "
                f"retrying in {delay:g}s: {last_error}",
                file=sys.stderr,
            )
            time.sleep(delay)

    raise ExtractionError(
        f"Request failed after {MAX_ATTEMPTS} attempts for {url}: {last_error}"
    ) from last_error


def _retry_delay(attempt: int, retry_after: str | None) -> float:
    if retry_after is not None:
        try:
            return min(max(float(retry_after), 0.0), 60.0)
        except ValueError:
            pass
    return min(2 ** (attempt - 1), 30)


def _get_expected_count() -> tuple[int, int, str]:
    params: dict[str, str | int | float] = {
        "format": "geojson",
        "starttime": START_TIME,
        "endtime": END_TIME,
        "minmagnitude": MIN_MAGNITUDE,
    }
    url = _build_url(COUNT_URL, params)
    try:
        result = json.loads(_request_bytes(url).decode("utf-8"))
        count = int(result["count"])
        maximum_allowed = int(result["maxAllowed"])
    except (UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError, ValueError) as error:
        raise ExtractionError(f"Invalid response from USGS count endpoint: {error}") from error

    if count < 0 or maximum_allowed <= 0:
        raise ExtractionError(
            f"Invalid count endpoint values: count={count}, maxAllowed={maximum_allowed}"
        )
    return count, maximum_allowed, url


def _parse_event_time(value: str, row_number: int) -> datetime:
    try:
        event_time = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise ExtractionError(
            f"Malformed event timestamp at CSV data row {row_number}: {value!r}"
        ) from error
    if event_time.tzinfo is None:
        raise ExtractionError(
            f"Event timestamp has no timezone at CSV data row {row_number}: {value!r}"
        )
    return event_time.astimezone(timezone.utc)


def _parse_csv_page(
    payload: bytes, expected_columns: list[str] | None
) -> tuple[list[str], list[list[str]]]:
    try:
        text = payload.decode("utf-8-sig")
        reader = csv.reader(io.StringIO(text, newline=""), strict=True)
        columns = next(reader)
        rows = list(reader)
    except (UnicodeDecodeError, csv.Error, StopIteration) as error:
        raise ExtractionError(f"USGS returned malformed or empty CSV: {error}") from error

    if not columns or any(not column for column in columns):
        raise ExtractionError("USGS CSV has an empty or missing header.")
    if len(set(columns)) != len(columns):
        raise ExtractionError("USGS CSV contains duplicate column names.")
    missing_columns = REQUIRED_COLUMNS.difference(columns)
    if missing_columns:
        raise ExtractionError(
            "USGS CSV is missing required columns: "
            + ", ".join(sorted(missing_columns))
        )
    if expected_columns is not None and columns != expected_columns:
        raise ExtractionError(
            "USGS CSV columns changed between pages; refusing to combine "
            "incompatible responses."
        )
    if any(len(row) != len(columns) for row in rows):
        bad_row = next(
            index + 1
            for index, row in enumerate(rows)
            if len(row) != len(columns)
        )
        raise ExtractionError(
            f"Malformed CSV data row {bad_row}: expected {len(columns)} fields."
        )
    return columns, rows


def _validate_event_rows(
    rows: list[list[str]], columns: list[str], first_row_number: int
) -> list[str]:
    positions = {column: index for index, column in enumerate(columns)}
    seen_ids: set[str] = set()
    previous_time: datetime | None = None
    event_ids: list[str] = []
    start = datetime.fromisoformat(START_TIME.replace("Z", "+00:00"))
    end = datetime.fromisoformat(END_TIME.replace("Z", "+00:00"))

    for offset, row in enumerate(rows):
        row_number = first_row_number + offset
        event_id = row[positions["id"]]
        if not event_id:
            raise ExtractionError(f"Missing event id at CSV data row {row_number}.")
        if event_id in seen_ids:
            raise ExtractionError(
                f"Repeated event id {event_id!r} in the paginated response; "
                "the API result may have shifted during extraction."
            )
        seen_ids.add(event_id)

        event_time = _parse_event_time(row[positions["time"]], row_number)
        if not start <= event_time <= end:
            raise ExtractionError(
                f"Event timestamp is outside the requested range at CSV "
                f"data row {row_number}: {row[positions['time']]!r}"
            )
        if previous_time is not None and event_time < previous_time:
            raise ExtractionError(
                f"Events are not in chronological order at CSV data row {row_number}."
            )
        previous_time = event_time

        try:
            latitude = float(row[positions["latitude"]])
            longitude = float(row[positions["longitude"]])
            magnitude = float(row[positions["mag"]])
        except ValueError as error:
            raise ExtractionError(
                f"Invalid latitude, longitude, or magnitude at CSV data row "
                f"{row_number}."
            ) from error
        if not all(math.isfinite(value) for value in (latitude, longitude, magnitude)):
            raise ExtractionError(
                f"Non-finite latitude, longitude, or magnitude at CSV data row "
                f"{row_number}."
            )
        if not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
            raise ExtractionError(
                f"Coordinates are outside global bounds at CSV data row {row_number}."
            )
        if magnitude < MIN_MAGNITUDE:
            raise ExtractionError(
                f"Magnitude is below the requested threshold at CSV data row "
                f"{row_number}: {magnitude}"
            )
        event_ids.append(event_id)

    return event_ids


def _write_atomically(
    output_path: Path,
    metadata_path: Path,
    columns: list[str],
    rows: list[list[str]],
    metadata: dict[str, Any],
) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    csv_temp = output_path.with_suffix(output_path.suffix + ".tmp")
    metadata_temp = metadata_path.with_suffix(metadata_path.suffix + ".tmp")
    try:
        with csv_temp.open("w", encoding="utf-8", newline="") as output_file:
            writer = csv.writer(output_file, lineterminator="\n")
            writer.writerow(columns)
            writer.writerows(rows)
        with metadata_temp.open("w", encoding="utf-8", newline="\n") as metadata_file:
            json.dump(metadata, metadata_file, indent=2, ensure_ascii=False)
            metadata_file.write("\n")
        csv_temp.replace(output_path)
        metadata_temp.replace(metadata_path)
    finally:
        csv_temp.unlink(missing_ok=True)
        metadata_temp.unlink(missing_ok=True)


def download() -> dict[str, Any]:
    started_at = _utc_now()
    expected_count, api_maximum, count_url = _get_expected_count()
    page_limit = min(REQUESTED_PAGE_LIMIT, api_maximum)
    if page_limit <= 0:
        raise ExtractionError(f"Invalid API page limit: {page_limit}")

    columns: list[str] | None = None
    all_rows: list[list[str]] = []
    seen_ids: set[str] = set()
    page_requests: list[dict[str, Any]] = []
    offset = 1

    while not page_requests or len(all_rows) < expected_count:
        params: dict[str, str | int | float] = {
            "format": "csv",
            "starttime": START_TIME,
            "endtime": END_TIME,
            "minmagnitude": MIN_MAGNITUDE,
            "orderby": "time-asc",
            "limit": page_limit,
            "offset": offset,
        }
        url = _build_url(QUERY_URL, params)
        page_columns, page_rows = _parse_csv_page(
            _request_bytes(url), columns
        )
        if columns is None:
            columns = page_columns
        if not page_rows and len(all_rows) < expected_count:
            raise ExtractionError(
                f"USGS returned no rows at offset {offset}, but the count endpoint "
                f"reported {expected_count} events."
            )
        if len(page_rows) > page_limit:
            raise ExtractionError(
                f"USGS returned {len(page_rows)} rows for limit={page_limit}."
            )

        page_ids = _validate_event_rows(page_rows, columns, len(all_rows) + 1)
        duplicates = seen_ids.intersection(page_ids)
        if duplicates:
            raise ExtractionError(
                "Repeated event ids across pages; refusing to save a potentially "
                f"incomplete extraction. Example id: {next(iter(duplicates))}"
            )
        seen_ids.update(page_ids)
        all_rows.extend(page_rows)
        page_requests.append(
            {"offset": offset, "returned_rows": len(page_rows), "url": url}
        )
        print(
            f"Downloaded page {len(page_requests)}: {len(page_rows)} rows "
            f"(total {len(all_rows)}/{expected_count})."
        )

        if len(all_rows) < expected_count and len(page_rows) < page_limit:
            raise ExtractionError(
                f"USGS returned a short page ({len(page_rows)} rows) before the "
                f"count endpoint total of {expected_count} was reached."
            )
        offset += len(page_rows)

    if len(all_rows) != expected_count:
        raise ExtractionError(
            f"Downloaded {len(all_rows)} rows, but the count endpoint reported "
            f"{expected_count}."
        )

    final_count, _, final_count_url = _get_expected_count()
    if final_count != expected_count:
        raise ExtractionError(
            "The USGS catalog count changed during extraction "
            f"(before={expected_count}, after={final_count}); rerun the download."
        )

    metadata_path = OUTPUT_PATH.with_suffix(".metadata.json")
    completed_at = _utc_now()
    metadata: dict[str, Any] = {
        "source": "USGS Earthquake Hazards Program FDSN Event Web Service",
        "source_url": API_ROOT,
        "query_url": QUERY_URL,
        "count_endpoint_url": count_url,
        "extraction_started_utc": started_at,
        "extraction_completed_utc": completed_at,
        "extraction_timestamp_utc": completed_at,
        "filters": {
            "starttime": START_TIME,
            "endtime": END_TIME,
            "date_range_utc": {
                "from_inclusive": "2024-01-01",
                "through_inclusive": "2025-12-31",
            },
            "minmagnitude": MIN_MAGNITUDE,
            "orderby": "time-asc",
            "format": "csv",
            "geographic_scope": (
                "Global: no latitude or longitude bounds supplied; the API "
                "default scope is latitude -90 to 90 and longitude -180 to 180."
            ),
        },
        "download_method": "USGS CSV query with count preflight and offset pagination",
        "page_limit": page_limit,
        "expected_row_count_from_count_endpoint": expected_count,
        "final_row_count_from_count_endpoint": final_count,
        "actual_row_count": len(all_rows),
        "columns": columns,
        "pagination_necessary": len(page_requests) > 1,
        "api_result_truncated_at_page_limit": any(
            page["returned_rows"] == page_limit for page in page_requests
        )
        and len(all_rows) > page_limit,
        "partitioning_necessary": False,
        "partitioning_used": False,
        "requests": [
            {"type": "count_preflight", "url": count_url},
            *page_requests,
            {"type": "count_postflight", "url": final_count_url},
        ],
        "csv_file": str(OUTPUT_PATH),
    }
    _write_atomically(OUTPUT_PATH, metadata_path, columns or [], all_rows, metadata)

    return {
        "csv_file": str(OUTPUT_PATH),
        "metadata_file": str(metadata_path),
        "row_count": len(all_rows),
        "columns": columns or [],
        "metadata": metadata,
    }


def main() -> int:
    try:
        result = download()
    except ExtractionError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    except OSError as error:
        print(f"ERROR: Could not write extraction files: {error}", file=sys.stderr)
        return 1

    print("USGS extraction completed and validated.")
    print(f"CSV file: {result['csv_file']}")
    print(f"Metadata file: {result['metadata_file']}")
    print(f"Rows: {result['row_count']}")
    print(f"Columns ({len(result['columns'])}): {', '.join(result['columns'])}")
    print(
        "Pagination required: "
        f"{result['metadata']['pagination_necessary']}; "
        "API page limit reached: "
        f"{result['metadata']['api_result_truncated_at_page_limit']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
