from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_PATH = PROJECT_ROOT / "data" / "processed" / "usgs_earthquakes_cleaned.csv"
REPORTS_PATH = PROJECT_ROOT / "reports"

REQUIRED_COLUMNS = {
    "time",
    "latitude",
    "longitude",
    "depth",
    "mag",
    "Year",
    "Month",
    "Hour",
    "DepthBand",
    "MagnitudeBand",
    "RegionGroup",
    "DayNightBand",
    "QualityBand",
    "type",
    "net",
}

NUMERIC_COLUMNS = (
    "latitude",
    "longitude",
    "depth",
    "mag",
    "nst",
    "gap",
    "rms",
    "Year",
    "Month",
    "Hour",
)


class DashboardDataError(ValueError):
    """Raised when an existing project data or report artifact is unusable."""


@st.cache_data(show_spinner="Loading the existing cleaned catalog...")
def load_cleaned_data() -> pd.DataFrame:
    if not DATA_PATH.is_file():
        raise DashboardDataError(
            f"Cleaned catalog not found at {DATA_PATH}. Run "
            r".\.venv\Scripts\python.exe src\profile_and_clean_data.py first."
        )

    try:
        frame = pd.read_csv(DATA_PATH, low_memory=False)
    except (OSError, UnicodeDecodeError, pd.errors.ParserError) as error:
        raise DashboardDataError(
            f"Could not read the cleaned catalog: {error}"
        ) from error

    missing_columns = REQUIRED_COLUMNS.difference(frame.columns)
    if missing_columns:
        raise DashboardDataError(
            "The cleaned catalog is missing required columns: "
            + ", ".join(sorted(missing_columns))
        )
    if frame.empty:
        raise DashboardDataError("The cleaned catalog contains no event rows.")

    frame["event_time_utc"] = pd.to_datetime(
        frame["time"], errors="coerce", utc=True
    )
    for column in NUMERIC_COLUMNS:
        if column in frame:
            original = frame[column]
            numeric = pd.to_numeric(original, errors="coerce")
            malformed = (
                original.notna()
                & original.astype(str).str.strip().ne("")
                & numeric.isna()
            )
            if malformed.any():
                raise DashboardDataError(
                    f"Column {column!r} contains malformed nonblank values."
                )
            frame[column] = numeric

    invalid_required = frame[
        ["event_time_utc", "latitude", "longitude", "depth", "mag"]
    ].isna().any(axis=1)
    if invalid_required.any():
        raise DashboardDataError(
            f"{int(invalid_required.sum())} catalog rows have invalid "
            "timestamps or required numeric values."
        )

    frame["event_year_utc"] = frame["event_time_utc"].dt.year
    frame["event_month_utc"] = frame["event_time_utc"].dt.month
    return frame


@st.cache_data(show_spinner=False)
def load_json_report(relative_path: str) -> dict[str, Any]:
    path = REPORTS_PATH / relative_path
    if not path.is_file():
        raise DashboardDataError(
            f"Existing report artifact is missing: {relative_path}"
        )
    try:
        with path.open("r", encoding="utf-8-sig") as source:
            report = json.load(source)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise DashboardDataError(
            f"Could not read report {relative_path}: {error}"
        ) from error
    if not isinstance(report, dict):
        raise DashboardDataError(f"Report {relative_path} is not a JSON object.")
    return report


def load_page_data() -> pd.DataFrame | None:
    try:
        return load_cleaned_data()
    except DashboardDataError as error:
        st.error(str(error))
        st.info("Check the existing project data files and rerun the cleaning step if needed.")
        return None


def load_page_report(relative_path: str) -> dict[str, Any] | None:
    try:
        return load_json_report(relative_path)
    except DashboardDataError as error:
        st.warning(str(error))
        st.info("The relevant analysis report is unavailable; no result is being substituted.")
        return None
