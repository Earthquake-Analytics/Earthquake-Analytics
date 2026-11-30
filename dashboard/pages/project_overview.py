from __future__ import annotations

import plotly.express as px
import streamlit as st

from dashboard.components.chrome import (
    metric_row,
    page_header,
    render_svg,
    section_heading,
    style_plotly_figure,
)
from dashboard.utils.data import PROJECT_ROOT, load_page_data, load_page_report


def render() -> None:
    page_header(
        "Earthquake & Seismic Event Analytics",
        "Enterprise project demonstration covering USGS catalog curation, a PostgreSQL "
        "batch data warehouse, OLAP reporting, exploratory data mining, and retrospective modeling.",
        eyebrow="Project Overview",
    )
    frame = load_page_data()
    if frame is None:
        return

    start = frame["event_time_utc"].min()
    end = frame["event_time_utc"].max()
    attribute_count = len(frame.columns) - 3
    metric_row(
        [
            (
                "Earthquake Events",
                f"{len(frame):,}",
                "Read directly from the cleaned USGS catalog CSV.",
            ),
            (
                "Dataset Attributes",
                f"{attribute_count:,}",
                "22 raw USGS fields + 11 curated attributes (excludes 3 dashboard-only parsed time fields).",
            ),
            (
                "UTC Coverage",
                f"{start.year}–{end.year}",
                f"Observed span: {start:%b %d, %Y} to {end:%b %d, %Y} UTC.",
            ),
            (
                "Magnitude Range",
                f"{frame['mag'].min():.1f}–{frame['mag'].max():.1f}",
                "Observed minimum and maximum magnitude in the cleaned catalog.",
            ),
        ]
    )

    st.write("")

    overview_col, source_col = st.columns([1.35, 1.0], gap="large")
    with overview_col:
        with st.container(border=True):
            st.markdown('<p class="ea-card-title">Project Objective</p>', unsafe_allow_html=True)
            st.write(
                "Design and demonstrate a reproducible seismic-event analytics workflow that "
                "extracts and curates USGS catalog records, structures them in a dimensional "
                "PostgreSQL warehouse, supports OLAP reporting, and applies exploratory data mining "
                "and regression experiments to recorded events."
            )
            st.divider()
            st.markdown('<p class="ea-card-title">Problem Statement</p>', unsafe_allow_html=True)
            st.write(
                "Raw earthquake catalogs are event-level, revision-prone records with uneven "
                "measurement metadata. This project validates and organizes those records into "
                "consistent time, region, depth, and magnitude dimensions for repeatable OLAP "
                "analysis while keeping model claims strictly within the limits of the observed catalog."
            )

    with source_col:
        with st.container(border=True):
            st.markdown('<p class="ea-card-title">Dataset Source</p>', unsafe_allow_html=True)
            st.markdown(
                "**Provider:** [USGS Earthquake Hazards Program — FDSN Event Web Service]"
                "(https://earthquake.usgs.gov/fdsnws/event/1)"
            )
            st.write(
                "Global catalog extract filtered to minimum magnitude 4.5 for UTC 2024–2025. "
                "This is a magnitude-filtered catalog rather than a complete census of smaller events."
            )
            metadata = load_page_report("../data/raw/usgs_earthquakes_2024_2025_m4_5.metadata.json")
            if metadata:
                filters = metadata.get("filters", {})
                row_count = metadata.get("actual_row_count")
                row_display = f"{row_count:,}" if isinstance(row_count, int) else "Not recorded"
                extraction_ts = metadata.get("extraction_timestamp_utc", "Not recorded")
                min_mag = filters.get("minmagnitude", "Not recorded")
                st.markdown(
                    f"""
                    <div>
                        <div class="ea-kv-row">
                            <span class="ea-kv-label">Extraction UTC</span>
                            <span class="ea-kv-value">{extraction_ts}</span>
                        </div>
                        <div class="ea-kv-row">
                            <span class="ea-kv-label">USGS-Reported Rows</span>
                            <span class="ea-kv-value">{row_display}</span>
                        </div>
                        <div class="ea-kv-row">
                            <span class="ea-kv-label">Magnitude Threshold</span>
                            <span class="ea-kv-value">≥ {min_mag}</span>
                        </div>
                        <div class="ea-kv-row">
                            <span class="ea-kv-label">Observed Window</span>
                            <span class="ea-kv-value">{start:%Y-%m-%d} to {end:%Y-%m-%d}</span>
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            else:
                st.caption("Extraction metadata is available in data/raw.")

    st.write("")
    section_heading(
        "Implemented Batch Architecture",
        "End-to-end implemented pipeline from USGS catalog ingestion through PostgreSQL warehouse and reporting.",
    )
    render_svg(str(PROJECT_ROOT / "diagrams" / "part_j_batch_architecture.svg"))

    st.write("")
    section_heading(
        "Technology Stack",
        "Tools and frameworks used across ingestion, warehouse storage, modeling, and reporting.",
    )
    technologies = [
        ("Ingestion", "Python standard library · USGS FDSN Event Web Service"),
        ("Analysis & ML", "Python · Pandas · NumPy · scikit-learn · mlxtend"),
        ("Visualization", "Matplotlib · Seaborn · Plotly · Streamlit"),
        ("Warehouse & OLAP", "PostgreSQL 18 · SQL fact constellation · Docker Compose"),
        ("Reporting", "Power BI preparation · 10 OLAP CSV exports · PDF summary"),
    ]
    st.dataframe(
        [{"Layer": layer, "Technologies": value} for layer, value in technologies],
        hide_index=True,
        width="stretch",
    )

    with st.expander("Explore observed catalog distribution", expanded=False):
        left, right = st.columns(2, gap="large")
        region_counts = (
            frame["RegionGroup"]
            .value_counts()
            .rename_axis("Region")
            .reset_index(name="Events")
        )
        region_fig = style_plotly_figure(
            px.bar(
                region_counts,
                x="Region",
                y="Events",
                color="Region",
                title="Events by project region",
            ),
            height=380,
        )
        region_fig.update_layout(showlegend=False)
        left.plotly_chart(region_fig, width="stretch")

        bands = (
            frame["MagnitudeBand"]
            .value_counts()
            .rename_axis("Magnitude band")
            .reset_index(name="Events")
        )
        band_fig = style_plotly_figure(
            px.bar(
                bands,
                x="Magnitude band",
                y="Events",
                title="Magnitude-band counts",
            ),
            height=380,
        )
        right.plotly_chart(band_fig, width="stretch")

    st.info(
        "The existing warehouse is batch-based. Distributed and streaming architectures shown "
        "on the Data Warehouse page are design proposals, not deployed services. Machine-learning "
        "models classify or estimate attributes of already cataloged events; they are not "
        "earthquake forecasts or warnings."
    )
