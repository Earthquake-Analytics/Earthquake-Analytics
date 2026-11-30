from __future__ import annotations

import plotly.express as px
import streamlit as st

from dashboard.components.chrome import metric_row, page_header, render_svg
from dashboard.utils.data import PROJECT_ROOT, load_page_data, load_page_report


def render() -> None:
    page_header(
        "Earthquake and Seismic Event Analytics",
        "A project demonstration of catalog curation, a batch data warehouse, OLAP, "
        "exploratory mining, and retrospective analysis.",
    )
    frame = load_page_data()
    if frame is None:
        return

    start = frame["event_time_utc"].min()
    end = frame["event_time_utc"].max()
    metric_row(
        [
            ("Cleaned catalog events", f"{len(frame):,}", "Read from the existing cleaned USGS CSV."),
            ("Dataset attributes", f"{len(frame.columns) - 3:,}", "Excludes three dashboard-only parsed time fields."),
            ("UTC coverage", f"{start.year}–{end.year}", f"{start:%b %d, %Y} to {end:%b %d, %Y}"),
            ("Magnitude range", f"{frame['mag'].min():.1f}–{frame['mag'].max():.1f}", "Observed in the cleaned catalog."),
        ]
    )

    overview, objective = st.columns([1.35, 1])
    with overview:
        st.subheader("Project objective")
        st.write(
            "Design and demonstrate a seismic-event analytics workflow that "
            "collects and curates USGS catalog records, organizes them in a "
            "dimensional PostgreSQL warehouse, supports OLAP reporting, and "
            "applies exploratory data mining to recorded events."
        )
        st.subheader("Problem statement")
        st.write(
            "Raw earthquake catalogs are event-level, revision-prone records. "
            "The project demonstrates how to validate and structure those "
            "records for repeatable time-, region-, and magnitude-based "
            "analysis while keeping experimental model claims within the "
            "limits of the observed catalog."
        )
    with objective:
        st.subheader("Dataset source")
        st.markdown(
            "[USGS Earthquake Hazards Program FDSN Event Web Service]"
            "(https://earthquake.usgs.gov/fdsnws/event/1)"
        )
        st.write(
            "Global catalog query; UTC 2024-01-01 through 2025-12-31; "
            "minimum magnitude 4.5. This is a magnitude-filtered catalog, "
            "not a complete census of smaller events."
        )
        metadata = load_page_report("../data/raw/usgs_earthquakes_2024_2025_m4_5.metadata.json")
        if metadata:
            filters = metadata.get("filters", {})
            st.caption(
                f"Extraction recorded: {metadata.get('extraction_timestamp_utc', 'not recorded')} · "
                f"USGS-reported rows: {metadata.get('actual_row_count', 'not recorded'):,}"
                if isinstance(metadata.get("actual_row_count"), int)
                else "Extraction metadata is available in data/raw."
            )
            st.caption(
                f"Requested magnitude threshold: {filters.get('minmagnitude', 'not recorded')}"
            )

    st.subheader("Implemented batch architecture")
    render_svg(str(PROJECT_ROOT / "diagrams" / "part_j_batch_architecture.svg"), height=390)

    st.subheader("Technologies")
    technologies = [
        ("Ingestion", "Python standard library · USGS FDSN"),
        ("Analysis", "Python · Pandas · NumPy · scikit-learn · mlxtend"),
        ("Visualization", "Matplotlib · Seaborn · Plotly · Streamlit"),
        ("Warehouse", "PostgreSQL · SQL · OLAP"),
        ("Reporting", "Power BI preparation · CSV exports · PDF report"),
    ]
    st.dataframe(
        [{"Layer": layer, "Technologies": value} for layer, value in technologies],
        hide_index=True,
        use_container_width=True,
    )

    with st.expander("Explore the observed catalog distribution"):
        left, right = st.columns(2)
        region_counts = frame["RegionGroup"].value_counts().rename_axis("Region").reset_index(name="Events")
        left.plotly_chart(
            px.bar(region_counts, x="Region", y="Events", color="Region", title="Events by project region"),
            use_container_width=True,
        )
        bands = frame["MagnitudeBand"].value_counts().rename_axis("Magnitude band").reset_index(name="Events")
        right.plotly_chart(
            px.bar(bands, x="Magnitude band", y="Events", title="Magnitude-band counts"),
            use_container_width=True,
        )

    st.info(
        "The existing warehouse is batch-based. Distributed and streaming "
        "architectures shown elsewhere are proposals, not deployed systems. "
        "Models classify or estimate attributes of already cataloged events; "
        "they are not earthquake forecasts or warnings."
    )
