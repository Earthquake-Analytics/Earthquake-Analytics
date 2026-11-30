"""Profile the raw USGS catalog, create a cleaned copy, and generate EDA charts.

The raw Phase 1 CSV is read-only. This script uses the Python standard library
so it can run in the existing Python 3.14 project environment.
"""

from __future__ import annotations

import csv
import hashlib
import html
import json
import math
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_PATH = PROJECT_ROOT / "data" / "raw" / "usgs_earthquakes_2024_2025_m4_5.csv"
METADATA_PATH = (
    PROJECT_ROOT / "data" / "raw" / "usgs_earthquakes_2024_2025_m4_5.metadata.json"
)
CLEANED_PATH = PROJECT_ROOT / "data" / "processed" / "usgs_earthquakes_cleaned.csv"
JSON_REPORT_PATH = PROJECT_ROOT / "reports" / "phase2_data_quality_report.json"
MARKDOWN_REPORT_PATH = PROJECT_ROOT / "reports" / "phase2_data_quality_report.md"
FIGURES_PATH = PROJECT_ROOT / "reports" / "figures"

REQUIRED_FIELDS = {"time", "latitude", "longitude", "depth", "mag", "id"}
NUMERIC_FIELDS = {
    "latitude",
    "longitude",
    "depth",
    "mag",
    "nst",
    "gap",
    "dmin",
    "rms",
    "horizontalError",
    "depthError",
    "magError",
    "magNst",
}
TIMESTAMP_FIELDS = {"time", "updated"}
DEPTH_LIMIT_KM = 700.0
SHALLOW_LIMIT_KM = 70.0
INTERMEDIATE_LIMIT_KM = 300.0
STRONG_MAGNITUDE = 6.0
SIGNIFICANT_MAGNITUDE = 7.0


class DataValidationError(Exception):
    """Raised when an input file cannot be profiled safely."""


def parse_timestamp(value: str) -> datetime | None:
    """Parse an ISO timestamp into UTC, returning None for invalid input."""
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(timezone.utc)


def parse_number(value: str) -> float | None:
    """Parse a finite numeric value; blank, malformed, NaN, and infinity fail."""
    if not value.strip():
        return None
    try:
        number = float(value)
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def read_inputs() -> tuple[list[str], list[dict[str, str]], dict[str, Any]]:
    """Load the catalog and its Phase 1 metadata without changing either file."""
    if not RAW_PATH.is_file():
        raise DataValidationError(f"Raw dataset was not found: {RAW_PATH}")
    if not METADATA_PATH.is_file():
        raise DataValidationError(f"Extraction metadata was not found: {METADATA_PATH}")

    try:
        metadata = json.loads(METADATA_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise DataValidationError(f"Could not read extraction metadata: {error}") from error

    try:
        with RAW_PATH.open(encoding="utf-8-sig", newline="") as source_file:
            reader = csv.DictReader(source_file, strict=True)
            columns = reader.fieldnames or []
            if not columns:
                raise DataValidationError("Raw CSV has no header row.")
            if len(set(columns)) != len(columns):
                raise DataValidationError("Raw CSV contains duplicate column names.")
            missing_required = REQUIRED_FIELDS.difference(columns)
            if missing_required:
                raise DataValidationError(
                    "Raw CSV is missing required columns: "
                    + ", ".join(sorted(missing_required))
                )

            rows: list[dict[str, str]] = []
            for record_number, row in enumerate(reader, start=2):
                if None in row or any(value is None for value in row.values()):
                    raise DataValidationError(
                        f"CSV row {record_number} does not match the header width."
                    )
                rows.append({column: row[column] for column in columns})
    except (OSError, UnicodeDecodeError, csv.Error) as error:
        raise DataValidationError(f"Could not parse raw CSV: {error}") from error
    return columns, rows, metadata


def _column_type(column: str, values: list[str]) -> str:
    """Describe the observed type; CSV values themselves are text."""
    nonblank = [value for value in values if value.strip()]
    if column in TIMESTAMP_FIELDS:
        return "UTC timestamp" if all(parse_timestamp(v) for v in nonblank) else "timestamp/text"
    if column in NUMERIC_FIELDS:
        if not nonblank:
            return "numeric (no nonblank values)"
        if all(parse_number(v) is not None for v in nonblank):
            if all(parse_number(v).is_integer() for v in nonblank):
                return "integer"
            return "number"
        return "numeric/text (invalid values present)"
    return "categorical/text"


def _categorical_profile(
    columns: list[str], rows: list[dict[str, str]]
) -> dict[str, dict[str, Any]]:
    profile: dict[str, dict[str, Any]] = {}
    for column in columns:
        if column in NUMERIC_FIELDS or column in TIMESTAMP_FIELDS:
            continue
        counts = Counter((row[column].strip() or "(missing)") for row in rows)
        ordered = counts.most_common()
        profile[column] = {
            "distinct_values": len(counts),
            "top_values": [
                {
                    "value": value,
                    "count": count,
                    "percentage": round(count / len(rows) * 100, 4) if rows else 0,
                }
                for value, count in ordered[:20]
            ],
            "full_distribution": (
                dict(sorted(counts.items())) if len(counts) <= 100 else None
            ),
            "distribution_note": (
                "Full distribution included."
                if len(counts) <= 100
                else "High-cardinality field; top 20 values included."
            ),
        }
    return profile


def _filter_expectations(metadata: dict[str, Any]) -> dict[str, Any]:
    filters = metadata.get("filters", {})
    date_range = filters.get("date_range_utc", {})
    start_text = filters.get("starttime")
    end_text = filters.get("endtime")
    if not start_text or not end_text:
        start_text = f"{date_range.get('from_inclusive', '')}T00:00:00Z"
        end_text = f"{date_range.get('through_inclusive', '')}T23:59:59.999Z"
    return {
        "start": parse_timestamp(str(start_text)),
        "end": parse_timestamp(str(end_text)),
        "minimum_magnitude": float(filters.get("minmagnitude", 4.5)),
        "start_text": start_text,
        "end_text": end_text,
    }


def profile_raw_data(
    columns: list[str], rows: list[dict[str, str]], metadata: dict[str, Any]
) -> dict[str, Any]:
    """Measure raw data shape, types, missing values, and potential anomalies."""
    row_count = len(rows)
    missing_counts = {
        column: sum(not row[column].strip() for row in rows) for column in columns
    }
    numeric_summary: dict[str, Any] = {}
    invalid_numeric_counts: dict[str, int] = {}
    for column in columns:
        if column not in NUMERIC_FIELDS:
            continue
        values = [parse_number(row[column]) for row in rows]
        valid = [value for value in values if value is not None]
        invalid_numeric_counts[column] = sum(
            bool(row[column].strip()) and value is None
            for row, value in zip(rows, values)
        )
        numeric_summary[column] = {
            "valid_count": len(valid),
            "missing_count": missing_counts[column],
            "invalid_nonblank_count": invalid_numeric_counts[column],
            "minimum": min(valid) if valid else None,
            "maximum": max(valid) if valid else None,
        }

    timestamp_profile: dict[str, Any] = {}
    for column in TIMESTAMP_FIELDS.intersection(columns):
        parsed = [parse_timestamp(row[column]) for row in rows]
        valid = [value for value in parsed if value is not None]
        timestamp_profile[column] = {
            "parsed_count": len(valid),
            "missing_count": missing_counts[column],
            "parsing_failure_count": sum(
                bool(row[column].strip()) and value is None
                for row, value in zip(rows, parsed)
            ),
            "minimum_utc": min(valid).isoformat().replace("+00:00", "Z")
            if valid
            else None,
            "maximum_utc": max(valid).isoformat().replace("+00:00", "Z")
            if valid
            else None,
        }

    ids = [row["id"].strip() for row in rows]
    exact_rows = [tuple(row[column] for column in columns) for row in rows]
    duplicate_id_count = len(ids) - len(set(ids))
    duplicate_row_count = len(exact_rows) - len(set(exact_rows))
    expectations = _filter_expectations(metadata)

    filter_violations = {
        "timestamp_missing_or_invalid": 0,
        "timestamp_before_start": 0,
        "timestamp_after_end": 0,
        "magnitude_missing_or_invalid": 0,
        "magnitude_below_threshold": 0,
    }
    suspicious = {
        "deep_events_over_300_km": [],
        "magnitude_7_or_greater": [],
        "non_earthquake_event_types": [],
    }
    for row in rows:
        event_time = parse_timestamp(row["time"])
        if event_time is None:
            filter_violations["timestamp_missing_or_invalid"] += 1
        elif expectations["start"] and event_time < expectations["start"]:
            filter_violations["timestamp_before_start"] += 1
        elif expectations["end"] and event_time > expectations["end"]:
            filter_violations["timestamp_after_end"] += 1

        magnitude = parse_number(row["mag"])
        if magnitude is None:
            filter_violations["magnitude_missing_or_invalid"] += 1
        elif magnitude < expectations["minimum_magnitude"]:
            filter_violations["magnitude_below_threshold"] += 1

        depth = parse_number(row["depth"])
        if (
            depth is not None
            and INTERMEDIATE_LIMIT_KM < depth <= DEPTH_LIMIT_KM
        ):
            suspicious["deep_events_over_300_km"].append(row["id"])
        if magnitude is not None and magnitude >= SIGNIFICANT_MAGNITUDE:
            suspicious["magnitude_7_or_greater"].append(row["id"])
        if row.get("type", "").strip().lower() not in {"", "earthquake"}:
            suspicious["non_earthquake_event_types"].append(
                {"id": row["id"], "type": row["type"]}
            )

    missing_percentages = {
        column: round(count / row_count * 100, 4) if row_count else 0
        for column, count in missing_counts.items()
    }
    metadata_row_count = metadata.get("actual_row_count")
    metadata_columns = metadata.get("columns")
    return {
        "row_count": row_count,
        "column_count": len(columns),
        "columns": columns,
        "observed_column_types": {
            column: _column_type(column, [row[column] for row in rows])
            for column in columns
        },
        "missing_values": {
            column: {
                "count": missing_counts[column],
                "percentage": missing_percentages[column],
            }
            for column in columns
        },
        "numeric_summary": numeric_summary,
        "timestamp_summary": timestamp_profile,
        "categorical_distributions": _categorical_profile(columns, rows),
        "event_id_unique_count": len(set(ids)),
        "duplicate_event_id_rows": duplicate_id_count,
        "duplicate_complete_rows": duplicate_row_count,
        "phase1_metadata_check": {
            "metadata_actual_row_count": metadata_row_count,
            "row_count_matches_metadata": (
                row_count == metadata_row_count
                if isinstance(metadata_row_count, int)
                else None
            ),
            "metadata_columns_match": (
                columns == metadata_columns if isinstance(metadata_columns, list) else None
            ),
            "extraction_timestamp_utc": metadata.get("extraction_timestamp_utc"),
            "source_url": metadata.get("source_url"),
            "filters": metadata.get("filters"),
        },
        "date_range_utc": timestamp_profile.get("time", {}),
        "magnitude_range": numeric_summary.get("mag", {}),
        "extraction_filter_check": {
            "expected_start_utc": expectations["start_text"],
            "expected_end_utc": expectations["end_text"],
            "minimum_magnitude": expectations["minimum_magnitude"],
            "violations": filter_violations,
            "all_rows_satisfy_stated_filters": not any(filter_violations.values()),
        },
        "invalid_coordinates": sum(
            (lat := parse_number(row["latitude"])) is None
            or (lon := parse_number(row["longitude"])) is None
            or not -90 <= lat <= 90
            or not -180 <= lon <= 180
            for row in rows
        ),
        "invalid_depth_bounds": sum(
            (depth := parse_number(row["depth"])) is None
            or depth < 0
            or depth > DEPTH_LIMIT_KM
            for row in rows
        ),
        "suspicious_but_retained": {
            name: {
                "count": len(event_ids),
                "sample_event_ids": event_ids[:20],
                "interpretation": {
                    "deep_events_over_300_km": (
                        "Unusual deep events. Values through 700 km are "
                        "physically plausible and retained."
                    ),
                    "magnitude_7_or_greater": (
                        "Large but valid earthquakes; not data errors."
                    ),
                    "non_earthquake_event_types": (
                        "Catalog event types other than 'earthquake'; inspect "
                        "the type before excluding them."
                    ),
                }[name],
            }
            for name, event_ids in suspicious.items()
        },
    }


def _raw_row_quality_flags(
    row: dict[str, str], columns: list[str]
) -> tuple[list[str], dict[str, float | datetime | None]]:
    flags: list[str] = []
    parsed: dict[str, float | datetime | None] = {}
    for column in REQUIRED_FIELDS:
        if not row.get(column, "").strip():
            flags.append(f"missing_required_{column}")

    event_time = parse_timestamp(row.get("time", ""))
    parsed["time"] = event_time
    if row.get("time", "").strip() and event_time is None:
        flags.append("invalid_time")

    numeric_values: dict[str, float | None] = {}
    for column in NUMERIC_FIELDS.intersection(columns):
        value_text = row.get(column, "")
        number = parse_number(value_text)
        numeric_values[column] = number
        parsed[column] = number
        if value_text.strip() and number is None:
            flags.append(f"invalid_numeric_{column}")
        if not value_text.strip() and column in REQUIRED_FIELDS:
            flags.append(f"missing_required_{column}")

    latitude = numeric_values.get("latitude")
    longitude = numeric_values.get("longitude")
    if latitude is not None and not -90 <= latitude <= 90:
        flags.append("invalid_latitude")
    if longitude is not None and not -180 <= longitude <= 180:
        flags.append("invalid_longitude")
    depth = numeric_values.get("depth")
    if depth is not None and not 0 <= depth <= DEPTH_LIMIT_KM:
        flags.append("invalid_depth_bounds")

    if "updated" in columns:
        updated_text = row.get("updated", "")
        updated = parse_timestamp(updated_text)
        parsed["updated"] = updated
        if updated_text.strip() and updated is None:
            flags.append("invalid_timestamp_updated")

    return flags, parsed


def clean_rows(
    columns: list[str],
    rows: list[dict[str, str]],
    metadata: dict[str, Any],
) -> tuple[list[str], list[dict[str, str]], dict[str, Any]]:
    """Exclude only invalid/duplicate records; retain valid unusual events."""
    expectations = _filter_expectations(metadata)
    excluded_rows: list[dict[str, str]] = []
    cleaned: list[dict[str, str]] = []
    rule_counts: Counter[str] = Counter()
    seen_ids: set[str] = set()
    seen_rows: set[tuple[str, ...]] = set()

    for row in rows:
        exact_key = tuple(row[column] for column in columns)
        event_id = row.get("id", "").strip()
        flags, parsed = _raw_row_quality_flags(row, columns)
        event_time = parsed.get("time")
        magnitude = parsed.get("mag")
        if (
            event_time is not None
            and expectations["start"]
            and event_time < expectations["start"]
        ):
            flags.append("outside_extraction_date_range")
        elif (
            event_time is not None
            and expectations["end"]
            and event_time > expectations["end"]
        ):
            flags.append("outside_extraction_date_range")
        if magnitude is not None and magnitude < expectations["minimum_magnitude"]:
            flags.append("below_extraction_magnitude_threshold")

        if exact_key in seen_rows:
            flags.append("duplicate_complete_row")
        if event_id and event_id in seen_ids:
            flags.append("duplicate_event_id")
        if event_id:
            seen_ids.add(event_id)
        seen_rows.add(exact_key)

        optional_review_flags = {
            flag
            for flag in flags
            if flag == "invalid_timestamp_updated"
            or (
                flag.startswith("invalid_numeric_")
                and flag.removeprefix("invalid_numeric_") not in REQUIRED_FIELDS
            )
        }
        exclusion_flags = set(flags).difference(optional_review_flags)
        for flag in set(flags):
            rule_counts[flag] += 1
        if exclusion_flags:
            excluded_rows.append(row)
            continue

        date_time = event_time
        depth = float(parsed["depth"])
        magnitude_value = float(magnitude)
        assert date_time is not None
        derived: dict[str, str] = {
            "Year": str(date_time.year),
            "Month": str(date_time.month),
            "Hour": str(date_time.hour),
            "DepthBand": depth_band(depth),
            "MagnitudeBand": magnitude_band(magnitude_value),
            "RegionGroup": region_group(
                float(parsed["latitude"]), float(parsed["longitude"])
            ),
            "IsShallow": str(depth < SHALLOW_LIMIT_KM).lower(),
            "IsStrongEvent": str(magnitude_value >= STRONG_MAGNITUDE).lower(),
            "IsSignificantEvent": str(
                magnitude_value >= SIGNIFICANT_MAGNITUDE
            ).lower(),
            "DayNightBand": (
                "Day (06:00-17:59 UTC)"
                if 6 <= date_time.hour < 18
                else "Night (18:00-05:59 UTC)"
            ),
        }
        if "tsunami" in columns:
            tsunami_value = row["tsunami"].strip()
            derived["TsunamiFlag"] = (
                "true"
                if tsunami_value.lower() in {"1", "true", "yes"}
                else "false"
                if tsunami_value.lower() in {"0", "false", "no"}
                else ""
            )

        invalid_optional = bool(optional_review_flags)
        missing_source_value = any(not row[column].strip() for column in columns)
        derived["QualityBand"] = (
            "Review"
            if invalid_optional
            else "Incomplete"
            if missing_source_value
            else "Good"
        )
        cleaned.append({**row, **derived})

    derived_columns = [
        "Year",
        "Month",
        "Hour",
        "DepthBand",
        "MagnitudeBand",
        "RegionGroup",
        "IsShallow",
        "IsStrongEvent",
        "IsSignificantEvent",
        "DayNightBand",
    ]
    if "tsunami" in columns:
        derived_columns.append("TsunamiFlag")
    derived_columns.append("QualityBand")
    rule_counts.setdefault("outside_extraction_date_range", 0)
    rule_counts.setdefault("below_extraction_magnitude_threshold", 0)
    rule_counts.setdefault("duplicate_event_id", 0)
    rule_counts.setdefault("duplicate_complete_row", 0)
    rule_counts.setdefault("invalid_latitude", 0)
    rule_counts.setdefault("invalid_longitude", 0)
    rule_counts.setdefault("invalid_depth_bounds", 0)
    rule_counts.setdefault("invalid_time", 0)
    rule_counts.setdefault("invalid_timestamp_updated", 0)
    for column in REQUIRED_FIELDS:
        rule_counts.setdefault(f"missing_required_{column}", 0)
    for column in NUMERIC_FIELDS.intersection(columns):
        rule_counts.setdefault(f"invalid_numeric_{column}", 0)
    for column in TIMESTAMP_FIELDS.intersection(columns):
        if column != "time":
            rule_counts.setdefault(f"invalid_timestamp_{column}", 0)

    missing_optional_values = {
        column: sum(not row[column].strip() for row in rows)
        for column in columns
        if column not in REQUIRED_FIELDS
    }
    cleaning_rule_details: dict[str, dict[str, Any]] = {}
    for rule, count in rule_counts.items():
        if rule.startswith("missing_required_"):
            field = rule.removeprefix("missing_required_")
            cleaning_rule_details[rule] = {
                "action": "Exclude record",
                "reason": f"Required field `{field}` is blank.",
                "affected_records": count,
                "affected_percentage": round(count / len(rows) * 100, 4) if rows else 0,
            }
        elif rule.startswith("invalid_numeric_"):
            field = rule.removeprefix("invalid_numeric_")
            required = field in REQUIRED_FIELDS
            cleaning_rule_details[rule] = {
                "action": "Exclude record" if required else "Retain and mark Review",
                "reason": (
                    f"Nonblank `{field}` is not a finite number."
                    if required
                    else f"Optional `{field}` is not a finite number; preserve its source value."
                ),
                "affected_records": count,
                "affected_percentage": round(count / len(rows) * 100, 4) if rows else 0,
            }
        elif rule == "invalid_time":
            cleaning_rule_details[rule] = {
                "action": "Exclude record",
                "reason": "The required event origin timestamp cannot be parsed.",
                "affected_records": count,
                "affected_percentage": round(count / len(rows) * 100, 4) if rows else 0,
            }
        elif rule == "invalid_timestamp_updated":
            cleaning_rule_details[rule] = {
                "action": "Retain and mark Review",
                "reason": "Optional `updated` timestamp cannot be parsed.",
                "affected_records": count,
                "affected_percentage": round(count / len(rows) * 100, 4) if rows else 0,
            }
        elif rule in {"invalid_latitude", "invalid_longitude"}:
            axis = "latitude" if rule == "invalid_latitude" else "longitude"
            cleaning_rule_details[rule] = {
                "action": "Exclude record",
                "reason": f"`{axis}` is outside valid global coordinate bounds.",
                "affected_records": count,
                "affected_percentage": round(count / len(rows) * 100, 4) if rows else 0,
            }
        elif rule == "invalid_depth_bounds":
            cleaning_rule_details[rule] = {
                "action": "Exclude record",
                "reason": f"Depth is outside the project validity interval 0-{DEPTH_LIMIT_KM:g} km.",
                "affected_records": count,
                "affected_percentage": round(count / len(rows) * 100, 4) if rows else 0,
            }
        elif rule == "outside_extraction_date_range":
            cleaning_rule_details[rule] = {
                "action": "Exclude record",
                "reason": "Event origin time is outside the Phase 1 extraction date range.",
                "affected_records": count,
                "affected_percentage": round(count / len(rows) * 100, 4) if rows else 0,
            }
        elif rule == "below_extraction_magnitude_threshold":
            cleaning_rule_details[rule] = {
                "action": "Exclude record",
                "reason": "Magnitude is below the Phase 1 minimum magnitude filter.",
                "affected_records": count,
                "affected_percentage": round(count / len(rows) * 100, 4) if rows else 0,
            }
        elif rule == "duplicate_event_id":
            cleaning_rule_details[rule] = {
                "action": "Exclude later duplicate",
                "reason": "Keep the first source row for each event ID.",
                "affected_records": count,
                "affected_percentage": round(count / len(rows) * 100, 4) if rows else 0,
            }
        elif rule == "duplicate_complete_row":
            cleaning_rule_details[rule] = {
                "action": "Exclude duplicate row",
                "reason": "The complete source row is an exact repeat.",
                "affected_records": count,
                "affected_percentage": round(count / len(rows) * 100, 4) if rows else 0,
            }
        else:
            cleaning_rule_details[rule] = {
                "action": "Review",
                "reason": "Data-quality issue identified during validation.",
                "affected_records": count,
                "affected_percentage": round(count / len(rows) * 100, 4) if rows else 0,
            }
    for column, count in missing_optional_values.items():
        rule = f"missing_optional_value:{column}"
        cleaning_rule_details[rule] = {
            "action": "Retain blank; do not impute",
            "reason": f"Optional source field `{column}` is absent.",
            "affected_records": count,
            "affected_percentage": round(count / len(rows) * 100, 4) if rows else 0,
        }

    cleaning_summary = {
        "input_row_count": len(rows),
        "output_row_count": len(cleaned),
        "excluded_row_count": len(excluded_rows),
        "cleaning_rule_affected_rows": dict(sorted(rule_counts.items())),
        "cleaning_rule_details": dict(sorted(cleaning_rule_details.items())),
        "optional_missing_values_retained_without_imputation": missing_optional_values,
        "quality_band_counts": dict(
            Counter(row["QualityBand"] for row in cleaned)
        ),
        "derived_columns": derived_columns,
    }
    return columns + derived_columns, cleaned, cleaning_summary


def depth_band(depth: float) -> str:
    if depth < SHALLOW_LIMIT_KM:
        return "Shallow (<70 km)"
    if depth <= INTERMEDIATE_LIMIT_KM:
        return "Intermediate (70-300 km)"
    return "Deep (>300 km)"


def magnitude_band(magnitude: float) -> str:
    if magnitude < 5:
        return "Light (4.5-<5.0)"
    if magnitude < 6:
        return "Moderate (5.0-<6.0)"
    if magnitude < 7:
        return "Strong (6.0-<7.0)"
    if magnitude < 8:
        return "Major (7.0-<8.0)"
    return "Great (>=8.0)"


def region_group(latitude: float, longitude: float) -> str:
    """Use broad hemisphere labels rather than claiming tectonic regions."""
    if latitude >= 60:
        return "Arctic"
    if latitude <= -60:
        return "Antarctic/Southern Ocean"
    if longitude < 0:
        return "Western Hemisphere"
    return "Eastern Hemisphere"


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_suffix(path.suffix + ".tmp")
    try:
        temporary_path.write_text(text, encoding="utf-8", newline="\n")
        temporary_path.replace(path)
    finally:
        temporary_path.unlink(missing_ok=True)


def write_cleaned_csv(
    columns: list[str], rows: list[dict[str, str]], output_path: Path
) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = output_path.with_suffix(output_path.suffix + ".tmp")
    try:
        with temporary_path.open("w", encoding="utf-8", newline="") as output_file:
            writer = csv.DictWriter(
                output_file, fieldnames=columns, extrasaction="raise", lineterminator="\n"
            )
            writer.writeheader()
            writer.writerows(rows)
        temporary_path.replace(output_path)
    finally:
        temporary_path.unlink(missing_ok=True)


def _svg_start(title: str, subtitle: str) -> list[str]:
    return [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="720" '
        'viewBox="0 0 1200 720" role="img">',
        "<style>text{font-family:Arial,sans-serif;fill:#263238}"
        ".title{font-size:27px;font-weight:bold}.subtitle{font-size:15px;fill:#52616b}"
        ".axis{stroke:#607d8b;stroke-width:1}.grid{stroke:#dbe3e7;stroke-width:1}"
        ".label{font-size:13px}.small{font-size:11px;fill:#52616b}</style>",
        '<rect width="1200" height="720" fill="#ffffff"/>',
        f'<text class="title" x="70" y="42">{html.escape(title)}</text>',
        f'<text class="subtitle" x="70" y="68">{html.escape(subtitle)}</text>',
    ]


def _write_svg(path: Path, parts: list[str]) -> None:
    parts.append("</svg>")
    _atomic_write_text(path, "\n".join(parts))


def _histogram(values: list[float], bins: int = 20) -> tuple[list[int], float, float]:
    minimum = min(values)
    maximum = max(values)
    if minimum == maximum:
        maximum = minimum + 1
    width = (maximum - minimum) / bins
    counts = [0] * bins
    for value in values:
        index = min(int((value - minimum) / width), bins - 1)
        counts[index] += 1
    return counts, minimum, maximum


def _draw_histogram(
    path: Path,
    title: str,
    x_label: str,
    values: list[float],
    bins: int = 20,
) -> None:
    counts, minimum, maximum = _histogram(values, bins)
    left, top, width, height = 90, 110, 1050, 500
    maximum_count = max(counts) or 1
    parts = _svg_start(title, f"{len(values):,} records; bins show observed values.")
    for tick in range(6):
        y = top + height - height * tick / 5
        value = maximum_count * tick / 5
        parts.extend(
            [
                f'<line class="grid" x1="{left}" y1="{y:.1f}" x2="{left + width}" y2="{y:.1f}"/>',
                f'<text class="small" text-anchor="end" x="{left - 10}" y="{y + 4:.1f}">{value:.0f}</text>',
            ]
        )
    bar_width = width / bins
    for index, count in enumerate(counts):
        bar_height = height * count / maximum_count
        x = left + index * bar_width
        y = top + height - bar_height
        parts.append(
            f'<rect x="{x + 1:.1f}" y="{y:.1f}" width="{max(bar_width - 2, 1):.1f}" '
            f'height="{bar_height:.1f}" fill="#1976a5"><title>{count:,} events</title></rect>'
        )
    for tick in range(6):
        value = minimum + (maximum - minimum) * tick / 5
        x = left + width * tick / 5
        parts.append(
            f'<text class="small" text-anchor="middle" x="{x:.1f}" y="{top + height + 24}">{value:.1f}</text>'
        )
    parts.extend(
        [
            f'<line class="axis" x1="{left}" y1="{top + height}" x2="{left + width}" y2="{top + height}"/>',
            f'<line class="axis" x1="{left}" y1="{top}" x2="{left}" y2="{top + height}"/>',
            f'<text class="label" text-anchor="middle" x="{left + width / 2}" y="675">{html.escape(x_label)}</text>',
            f'<text class="label" text-anchor="middle" transform="translate(25 {top + height / 2}) rotate(-90)">Event count</text>',
        ]
    )
    _write_svg(path, parts)


def _draw_monthly_events(path: Path, rows: list[dict[str, str]]) -> None:
    counts: Counter[tuple[int, int]] = Counter()
    for row in rows:
        event_time = parse_timestamp(row["time"])
        if event_time is not None:
            counts[(event_time.year, event_time.month)] += 1
    months = [(year, month) for year in (2024, 2025) for month in range(1, 13)]
    values = [counts[month] for month in months]
    left, top, width, height = 90, 110, 1050, 500
    maximum = max(values) or 1
    parts = _svg_start(
        "Earthquake events over time",
        "Monthly event counts using the UTC origin time.",
    )
    for tick in range(6):
        y = top + height - height * tick / 5
        count = maximum * tick / 5
        parts.extend(
            [
                f'<line class="grid" x1="{left}" y1="{y:.1f}" x2="{left + width}" y2="{y:.1f}"/>',
                f'<text class="small" text-anchor="end" x="{left - 10}" y="{y + 4:.1f}">{count:.0f}</text>',
            ]
        )
    points = []
    for index, count in enumerate(values):
        x = left + width * index / (len(values) - 1)
        y = top + height - height * count / maximum
        points.append(f"{x:.1f},{y:.1f}")
        if index % 2 == 0:
            label = f"{months[index][0]}-{months[index][1]:02d}"
            parts.append(
                f'<text class="small" text-anchor="middle" x="{x:.1f}" y="{top + height + 24}">{label}</text>'
            )
    parts.extend(
        [
            f'<polyline points="{" ".join(points)}" fill="none" stroke="#1976a5" stroke-width="3"/>',
            f'<line class="axis" x1="{left}" y1="{top + height}" x2="{left + width}" y2="{top + height}"/>',
            f'<line class="axis" x1="{left}" y1="{top}" x2="{left}" y2="{top + height}"/>',
            f'<text class="label" text-anchor="middle" x="{left + width / 2}" y="675">Month (UTC)</text>',
            f'<text class="label" text-anchor="middle" transform="translate(25 {top + height / 2}) rotate(-90)">Event count</text>',
        ]
    )
    for point in points:
        x, y = point.split(",")
        parts.append(f'<circle cx="{x}" cy="{y}" r="4" fill="#1976a5"/>')
    _write_svg(path, parts)


def _draw_geographic_pattern(path: Path, rows: list[dict[str, str]]) -> None:
    columns_count, rows_count = 36, 18
    grid = [[0 for _ in range(columns_count)] for _ in range(rows_count)]
    for row in rows:
        latitude = float(row["latitude"])
        longitude = float(row["longitude"])
        x_index = min(int((longitude + 180) / 360 * columns_count), columns_count - 1)
        y_index = min(int((90 - latitude) / 180 * rows_count), rows_count - 1)
        grid[y_index][x_index] += 1
    maximum = max(max(row) for row in grid) or 1
    left, top, width, height = 90, 110, 1050, 500
    cell_width, cell_height = width / columns_count, height / rows_count
    parts = _svg_start(
        "Global epicenter pattern",
        "Equirectangular latitude/longitude grid; color represents event count per 10° cell.",
    )
    for y_index, grid_row in enumerate(grid):
        for x_index, count in enumerate(grid_row):
            intensity = math.log1p(count) / math.log1p(maximum)
            red = int(239 - 175 * intensity)
            green = int(246 - 105 * intensity)
            blue = int(250 - 25 * intensity)
            color = f"#{red:02x}{green:02x}{blue:02x}"
            x = left + x_index * cell_width
            y = top + y_index * cell_height
            parts.append(
                f'<rect x="{x:.2f}" y="{y:.2f}" width="{cell_width:.2f}" '
                f'height="{cell_height:.2f}" fill="{color}" stroke="#ffffff" stroke-width="0.6">'
                f"<title>{count:,} events</title></rect>"
            )
    for longitude in (-180, -120, -60, 0, 60, 120, 180):
        x = left + (longitude + 180) / 360 * width
        parts.extend(
            [
                f'<line class="axis" x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{top + height}"/>',
                f'<text class="small" text-anchor="middle" x="{x:.1f}" y="{top + height + 22}">{longitude}°</text>',
            ]
        )
    for latitude in (-90, -60, -30, 0, 30, 60, 90):
        y = top + (90 - latitude) / 180 * height
        parts.extend(
            [
                f'<line class="axis" x1="{left}" y1="{y:.1f}" x2="{left + width}" y2="{y:.1f}"/>',
                f'<text class="small" text-anchor="end" x="{left - 8}" y="{y + 4:.1f}">{latitude}°</text>',
            ]
        )
    parts.extend(
        [
            f'<text class="label" text-anchor="middle" x="{left + width / 2}" y="675">Longitude</text>',
            f'<text class="label" text-anchor="middle" transform="translate(25 {top + height / 2}) rotate(-90)">Latitude</text>',
            f'<text class="small" x="{left}" y="635">Cell counts use a logarithmic color scale; cell size is 10° × 10°.</text>',
        ]
    )
    _write_svg(path, parts)


def create_charts(rows: list[dict[str, str]]) -> list[str]:
    FIGURES_PATH.mkdir(parents=True, exist_ok=True)
    magnitudes = [float(row["mag"]) for row in rows]
    depths = [float(row["depth"]) for row in rows]
    _draw_histogram(
        FIGURES_PATH / "magnitude_distribution.svg",
        "Magnitude distribution",
        "Magnitude (USGS reported value)",
        magnitudes,
    )
    _draw_monthly_events(FIGURES_PATH / "events_over_time.svg", rows)
    _draw_histogram(
        FIGURES_PATH / "depth_distribution.svg",
        "Earthquake depth distribution",
        "Depth (km)",
        depths,
    )
    _draw_geographic_pattern(FIGURES_PATH / "global_epicenter_pattern.svg", rows)
    return [
        str(FIGURES_PATH / "magnitude_distribution.svg"),
        str(FIGURES_PATH / "events_over_time.svg"),
        str(FIGURES_PATH / "depth_distribution.svg"),
        str(FIGURES_PATH / "global_epicenter_pattern.svg"),
    ]


def assumptions() -> dict[str, Any]:
    return {
        "DepthBand": {
            "shallow": "depth < 70 km",
            "intermediate": "70 km <= depth <= 300 km",
            "deep": "depth > 300 km",
            "is_shallow": "depth < 70 km",
            "project_assumption": (
                "Conventional broad depth grouping; used here as a documented "
                "project classification, not a USGS-provided field."
            ),
        },
        "MagnitudeBand": {
            "Light": "4.5 <= magnitude < 5.0",
            "Moderate": "5.0 <= magnitude < 6.0",
            "Strong": "6.0 <= magnitude < 7.0",
            "Major": "7.0 <= magnitude < 8.0",
            "Great": "magnitude >= 8.0",
            "project_assumption": "Magnitude class boundaries are project groupings.",
        },
        "IsStrongEvent": {
            "threshold": f"magnitude >= {STRONG_MAGNITUDE}",
            "project_assumption": "Chosen for this project; not a USGS flag.",
        },
        "IsSignificantEvent": {
            "threshold": f"magnitude >= {SIGNIFICANT_MAGNITUDE}",
            "project_assumption": (
                "Magnitude-only proxy selected for this project. It is not the "
                "USGS significance score and does not encode impact or felt reports."
            ),
        },
        "DayNightBand": {
            "day": "06:00 <= UTC hour < 18:00",
            "night": "18:00 <= UTC hour < 06:00",
            "project_assumption": (
                "UTC is used consistently because a local-time-zone conversion "
                "is not defined by the project requirements."
            ),
        },
        "RegionGroup": {
            "rules": (
                "latitude >= 60: Arctic; latitude <= -60: Antarctic/Southern "
                "Ocean; otherwise longitude < 0: Western Hemisphere; otherwise "
                "Eastern Hemisphere."
            ),
            "project_assumption": (
                "Coarse coordinate-based groups for descriptive EDA only; not "
                "continents, tectonic plates, or authoritative geographic regions."
            ),
        },
        "TsunamiFlag": {
            "source_column_available": False,
            "decision": (
                "The Phase 1 CSV has no tsunami field, so no tsunami flag is "
                "invented or added."
            ),
        },
        "QualityBand": {
            "Good": "No missing source fields or optional-field parsing issues.",
            "Incomplete": (
                "At least one source field is missing; missing optional values "
                "are retained and not imputed."
            ),
            "Review": "An invalid nonblank optional numeric/timestamp value is retained.",
        },
        "cleaning": {
            "required_fields": sorted(REQUIRED_FIELDS),
            "valid_coordinate_bounds": {
                "latitude": "-90 <= latitude <= 90 degrees",
                "longitude": "-180 <= longitude <= 180 degrees",
            },
            "depth_bounds": f"0 <= depth <= {DEPTH_LIMIT_KM} km",
            "duplicate_policy": (
                "Keep the first original row for an event ID and exclude later "
                "rows with that ID; exact duplicate rows are reported separately."
            ),
            "missing_optional_values": (
                "Keep blanks as blanks; no imputation is performed."
            ),
            "unusual_valid_events": (
                "Magnitude >= 7, depth > 300 km through 700 km, and non-earthquake "
                "catalog types are reported but retained unless another validity rule fails."
            ),
        },
    }


def _markdown_table(headers: list[str], rows: list[list[str]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    lines.extend("| " + " | ".join(row) + " |" for row in rows)
    return "\n".join(lines)


def build_markdown_report(report: dict[str, Any]) -> str:
    raw = report["raw_profile"]
    cleaning = report["cleaning"]
    filters = raw["extraction_filter_check"]
    missing_rows = [
        [f"`{column}`", str(item["count"]), f"{item['percentage']:.4f}%"]
        for column, item in raw["missing_values"].items()
        if item["count"]
    ]
    numeric_rows = [
        [
            f"`{column}`",
            str(item["valid_count"]),
            str(item["missing_count"]),
            str(item["invalid_nonblank_count"]),
            str(item["minimum"]),
            str(item["maximum"]),
        ]
        for column, item in raw["numeric_summary"].items()
    ]
    category_lines = []
    for column, item in raw["categorical_distributions"].items():
        values = ", ".join(
            f"`{entry['value']}` ({entry['count']}, {entry['percentage']:.2f}%)"
            for entry in item["top_values"][:10]
        )
        category_lines.append(
            f"- **{column}** ({item['distinct_values']} distinct): {values}"
        )
    cleaning_rows = [
        [
            f"`{rule}`",
            f"{item['action']}: {item['reason']}",
            f"{item['affected_records']} ({item['affected_percentage']:.4f}%)",
        ]
        for rule, item in cleaning["cleaning_rule_details"].items()
    ]
    derived_lines = []
    for column, item in report["derived_attribute_distributions"].items():
        values = ", ".join(
            f"{entry['value']}={entry['count']} ({entry['percentage']:.2f}%)"
            for entry in item[:12]
        )
        derived_lines.append(f"- **{column}**: {values}")
    chart_links = [
        f"- [{Path(path).name}](figures/{Path(path).name})"
        for path in report["charts"]
    ]
    lines = [
        "# Phase 2 data profiling and quality report",
        "",
        f"Generated (UTC): `{report['generated_at_utc']}`",
        "",
        "## Dataset overview",
        "",
        f"- Raw source: `{report['input_file']}`",
        f"- Raw SHA-256: `{report['raw_sha256']}`",
        f"- Rows: **{raw['row_count']:,}**",
        f"- Columns: **{raw['column_count']}**",
        f"- Event IDs unique: **{raw['event_id_unique_count']:,} / {raw['row_count']:,}**",
        f"- Exact duplicate rows: **{raw['duplicate_complete_rows']:,}**",
        f"- Duplicate event-ID rows: **{raw['duplicate_event_id_rows']:,}**",
        f"- Event-time range: `{raw['date_range_utc'].get('minimum_utc')}` to "
        f"`{raw['date_range_utc'].get('maximum_utc')}`",
        f"- Magnitude range: `{raw['magnitude_range'].get('minimum')}` to "
        f"`{raw['magnitude_range'].get('maximum')}`",
        f"- Expected extraction window: `{filters['expected_start_utc']}` through "
        f"`{filters['expected_end_utc']}`; minimum magnitude "
        f"`{filters['minimum_magnitude']}`",
        f"- Stated extraction date/magnitude filters satisfied: "
        f"**{filters['all_rows_satisfy_stated_filters']}**",
        f"- Phase 1 metadata row count / columns match: "
        f"**{raw['phase1_metadata_check']['row_count_matches_metadata']} / "
        f"{raw['phase1_metadata_check']['metadata_columns_match']}**",
        f"- Phase 1 extraction timestamp (UTC): "
        f"`{raw['phase1_metadata_check']['extraction_timestamp_utc']}`",
        "",
        "CSV stores values as text; the following data types are inferred from "
        "the values and field meanings, not embedded in the file.",
        "",
        _markdown_table(
            ["Column", "Observed/inferred type"],
            [
                [f"`{column}`", value]
                for column, value in raw["observed_column_types"].items()
            ],
        ),
        "",
        "## Missing values",
        "",
        _markdown_table(["Column", "Missing count", "Percent of rows"], missing_rows)
        if missing_rows
        else "No missing values were found.",
        "",
        "Missing optional measurements remain blank in the cleaned output. No "
        "values were imputed.",
        "",
        "## Numeric profile and validity checks",
        "",
        _markdown_table(
            ["Field", "Valid", "Missing", "Invalid nonblank", "Minimum", "Maximum"],
            numeric_rows,
        ),
        "",
        f"- Invalid/out-of-bounds coordinates: {raw['invalid_coordinates']:,}",
        f"- Invalid depth bounds (<0 or >700 km): {raw['invalid_depth_bounds']:,}",
        f"- Timestamp parsing failures (`time` / `updated`): "
        f"{sum(item['parsing_failure_count'] for item in raw['timestamp_summary'].values()):,}",
        f"- Filter violations: `{json.dumps(filters['violations'], sort_keys=True)}`",
        "",
        "## Categorical distributions",
        "",
        *category_lines,
        "",
        "## Unusual but retained records",
        "",
        "These categories are unusual or noteworthy, not automatically invalid. "
        "Counts are independent and may overlap.",
    ]
    for name, item in raw["suspicious_but_retained"].items():
        sample_ids = [
            (
                f"{sample['id']} ({sample['type']})"
                if isinstance(sample, dict)
                else str(sample)
            )
            for sample in item["sample_event_ids"]
        ]
        lines.append(
            f"- **{name}**: {item['count']:,}. {item['interpretation']} "
            f"Sample IDs: `{', '.join(sample_ids) or 'none'}`"
        )
    lines.extend(
        [
            "",
            "## Cleaning decisions and record counts",
            "",
            f"- Input records: **{cleaning['input_row_count']:,}**",
            f"- Output records: **{cleaning['output_row_count']:,}**",
            f"- Excluded records: **{cleaning['excluded_row_count']:,}**",
            "",
            _markdown_table(
                ["Rule/issue", "Decision and reason", "Affected records"],
                cleaning_rows,
            ),
            "",
            "A record can be affected by more than one rule, so per-rule counts "
            "can overlap. The excluded-record total is the unique number not "
            "written to the cleaned dataset.",
            "",
            "Cleaning rules:",
            "- Exclude records with missing/invalid required fields (`time`, "
            "`latitude`, `longitude`, `depth`, `mag`, `id`).",
            "- Exclude invalid coordinates, depths outside 0-700 km, timestamps "
            "outside the extraction date range, and magnitudes below the stated "
            "Phase 1 threshold.",
            "- For repeated event IDs, retain the first source row and exclude "
            "later rows. Exact duplicate rows are counted as a separate issue.",
            "- Retain optional-field blanks without imputation. Optional numeric "
            "or `updated` parse problems are retained and marked `Review`.",
            "- Retain high magnitudes, deep events up to 700 km, and other "
            "catalog event types as potentially valid records.",
            "",
            "## Derived attributes and project assumptions",
            "",
            "Year, Month, and Hour use the UTC event origin timestamp. DepthBand, "
            "MagnitudeBand, IsShallow, IsStrongEvent, IsSignificantEvent, "
            "DayNightBand, RegionGroup, and QualityBand use the explicit rules "
            "recorded in the machine-readable report under `assumptions`.",
            "",
            f"- `IsStrongEvent`: magnitude >= {STRONG_MAGNITUDE} (project assumption).",
            f"- `IsSignificantEvent`: magnitude >= {SIGNIFICANT_MAGNITUDE}; this is "
            "a project magnitude proxy, not the USGS significance score.",
            "- `RegionGroup` is a coarse coordinate-based hemisphere/polar label, "
            "not a tectonic plate or official region.",
            "- `TsunamiFlag` was not created because no tsunami field exists in "
            "the Phase 1 CSV.",
            "",
            "Derived attribute distributions (count and percent of cleaned rows):",
            "",
            *derived_lines,
            "",
            "## EDA charts",
            "",
            *chart_links,
            "",
            "The geographic chart bins events into 10° latitude/longitude cells "
            "and uses logarithmic color scaling. These plots describe this "
            "extracted catalog; they do not establish causal or predictive findings.",
            "",
            "## Limitations",
            "",
            "- The source catalog can be revised after extraction.",
            "- CSV fields are text; inferred types in this report are based on "
            "field semantics and parseability.",
            "- `RegionGroup` and event significance are project-defined summaries.",
            "- Event magnitude is not a direct measure of local damage; this "
            "phase performs descriptive analysis only.",
            "",
        ]
    )
    return "\n".join(lines)


def generate_report(
    raw_sha256: str,
    raw_profile: dict[str, Any],
    cleaning: dict[str, Any],
    cleaned_rows: list[dict[str, str]],
    charts: list[str],
) -> dict[str, Any]:
    derived_attribute_distributions: dict[str, list[dict[str, Any]]] = {}
    for column in cleaning["derived_columns"]:
        counts = Counter(row[column] for row in cleaned_rows)
        if column in {"Year", "Month", "Hour"}:
            ordered_counts = sorted(counts.items(), key=lambda item: int(item[0]))
        else:
            ordered_counts = sorted(counts.items())
        derived_attribute_distributions[column] = [
            {
                "value": value,
                "count": count,
                "percentage": (
                    round(count / len(cleaned_rows) * 100, 4)
                    if cleaned_rows
                    else 0
                ),
            }
            for value, count in ordered_counts
        ]
    return {
        "report_name": "Phase 2 data profiling and quality assessment",
        "generated_at_utc": datetime.now(timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z"),
        "input_file": str(RAW_PATH),
        "raw_sha256": raw_sha256,
        "cleaned_file": str(CLEANED_PATH),
        "raw_profile": raw_profile,
        "cleaning": cleaning,
        "derived_attribute_distributions": derived_attribute_distributions,
        "assumptions": assumptions(),
        "charts": charts,
        "limitations": [
            "USGS catalog contents can be revised after extraction.",
            "CSV values are text; inferred types are based on parseability and field semantics.",
            "RegionGroup and event significance are project-defined, not USGS classifications.",
            "No tsunami field is present in the Phase 1 CSV.",
            "Charts and summaries are descriptive and do not establish causal or predictive findings.",
        ],
    }


def main() -> int:
    try:
        raw_hash_before = hashlib.sha256(RAW_PATH.read_bytes()).hexdigest()
        columns, raw_rows, metadata = read_inputs()
        raw_profile = profile_raw_data(columns, raw_rows, metadata)
        output_columns, cleaned_rows, cleaning = clean_rows(
            columns, raw_rows, metadata
        )

        raw_hash_after = hashlib.sha256(RAW_PATH.read_bytes()).hexdigest()
        if raw_hash_before != raw_hash_after:
            raise DataValidationError(
                "Raw CSV changed while profiling; no Phase 2 outputs were written."
            )

        write_cleaned_csv(output_columns, cleaned_rows, CLEANED_PATH)
        charts = create_charts(cleaned_rows)
        report = generate_report(
            raw_hash_before, raw_profile, cleaning, cleaned_rows, charts
        )
        _atomic_write_text(
            JSON_REPORT_PATH,
            json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        )
        _atomic_write_text(MARKDOWN_REPORT_PATH, build_markdown_report(report))
    except (DataValidationError, OSError, csv.Error, ValueError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1

    print("Phase 2 profiling and cleaning completed.")
    print(f"Raw input: {RAW_PATH}")
    print(f"Raw SHA-256 unchanged: {raw_hash_before}")
    print(
        f"Rows: {cleaning['input_row_count']:,} raw -> "
        f"{cleaning['output_row_count']:,} cleaned "
        f"({cleaning['excluded_row_count']:,} excluded)"
    )
    print(f"Cleaned dataset: {CLEANED_PATH}")
    print(f"Machine-readable report: {JSON_REPORT_PATH}")
    print(f"Readable report: {MARKDOWN_REPORT_PATH}")
    print(f"EDA charts: {len(charts)} SVG files in {FIGURES_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
