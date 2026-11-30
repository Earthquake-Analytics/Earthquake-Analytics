from __future__ import annotations

import calendar

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from dashboard.components.chrome import page_header
from dashboard.utils.data import load_page_data


def render() -> None:
    page_header(
        "Exploratory Data Analysis",
        "Interactive views use the existing cleaned USGS catalog. Filters affect "
        "the charts and observations on this page.",
    )
    frame = load_page_data()
    if frame is None:
        return

    filter_years, filter_regions = st.columns(2)
    years = sorted(frame["event_year_utc"].dropna().astype(int).unique().tolist())
    regions = sorted(frame["RegionGroup"].dropna().astype(str).unique().tolist())
    selected_years = filter_years.multiselect("UTC year", years, default=years, key="eda_years")
    selected_regions = filter_regions.multiselect("Project region", regions, default=regions, key="eda_regions")
    filtered = frame[
        frame["event_year_utc"].isin(selected_years)
        & frame["RegionGroup"].astype(str).isin(selected_regions)
    ].copy()
    if filtered.empty:
        st.warning("These filters do not match any catalog rows.")
        return

    total = len(filtered)
    shallow = filtered["DepthBand"].eq("Shallow (<70 km)").mean() * 100
    metrics = st.columns(4)
    metrics[0].metric("Filtered events", f"{total:,}")
    metrics[1].metric("Mean magnitude", f"{filtered['mag'].mean():.3f}")
    metrics[2].metric("Median depth", f"{filtered['depth'].median():.1f} km")
    metrics[3].metric("Shallow events", f"{shallow:.1f}%", "Project-defined depth below 70 km.")

    row_one_left, row_one_right = st.columns(2)
    with row_one_left:
        st.plotly_chart(
            px.histogram(
                filtered,
                x="mag",
                nbins=36,
                color_discrete_sequence=["#168aad"],
                title="Magnitude distribution",
                labels={"mag": "Magnitude", "count": "Events"},
            ),
            use_container_width=True,
        )
    with row_one_right:
        st.plotly_chart(
            px.histogram(
                filtered,
                x="depth",
                nbins=40,
                color_discrete_sequence=["#52b788"],
                title="Earthquake depth distribution",
                labels={"depth": "Depth (km)", "count": "Events"},
            ),
            use_container_width=True,
        )

    monthly = (
        filtered.set_index("event_time_utc")
        .resample("MS")
        .size()
        .rename("Events")
        .reset_index()
    )
    monthly["UTC month"] = monthly["event_time_utc"].dt.strftime("%Y-%m")
    year_month_left, year_month_right = st.columns(2)
    with year_month_left:
        st.plotly_chart(
            px.line(
                monthly,
                x="event_time_utc",
                y="Events",
                markers=True,
                title="Events over time (monthly, UTC)",
                labels={"event_time_utc": "Month", "Events": "Catalog events"},
            ),
            use_container_width=True,
        )
    with year_month_right:
        by_year = (
            filtered.groupby("event_year_utc", as_index=False)
            .agg(Events=("mag", "size"), Mean_magnitude=("mag", "mean"))
        )
        st.plotly_chart(
            px.bar(
                by_year,
                x="event_year_utc",
                y="Events",
                color="event_year_utc",
                title="Year-wise event comparison",
                labels={"event_year_utc": "UTC year"},
            ),
            use_container_width=True,
        )

    month_counts = (
        filtered.groupby(["event_year_utc", "event_month_utc"])
        .size()
        .rename("Events")
        .reset_index()
    )
    month_counts["Month"] = month_counts["event_month_utc"].map(
        lambda value: calendar.month_abbr[int(value)]
    )
    st.plotly_chart(
        px.line(
            month_counts,
            x="Month",
            y="Events",
            color="event_year_utc",
            markers=True,
            category_orders={"Month": list(calendar.month_abbr)[1:]},
            title="Monthly pattern by year",
            labels={"event_year_utc": "UTC year"},
        ),
        use_container_width=True,
    )

    region_counts = (
        filtered.groupby("RegionGroup", as_index=False)
        .agg(Events=("mag", "size"), Mean_magnitude=("mag", "mean"))
        .sort_values("Events", ascending=False)
    )
    region_left, region_right = st.columns([0.85, 1.15])
    with region_left:
        st.plotly_chart(
            px.bar(
                region_counts,
                x="Events",
                y="RegionGroup",
                orientation="h",
                color="RegionGroup",
                title="Regional event counts",
                labels={"RegionGroup": "Project-defined region"},
            ),
            use_container_width=True,
        )
    with region_right:
        map_frame = filtered
        if len(map_frame) > 5000:
            map_frame = map_frame.sample(n=5000, random_state=42)
        st.plotly_chart(
            px.scatter_geo(
                map_frame,
                lon="longitude",
                lat="latitude",
                color="RegionGroup",
                size="mag",
                hover_name="place" if "place" in map_frame else None,
                hover_data={"mag": True, "depth": True, "event_time_utc": True},
                projection="natural earth",
                title="Catalog event locations",
                labels={"longitude": "Longitude", "latitude": "Latitude", "RegionGroup": "Project region"},
            ),
            use_container_width=True,
        )
        st.caption(
            f"Regional counts use all {total:,} filtered events. The map shows "
            f"{len(map_frame):,} event locations for readability."
        )

    numeric_columns = [
        column
        for column in ["latitude", "longitude", "depth", "mag", "nst", "gap", "rms"]
        if column in filtered
    ]
    correlation = filtered[numeric_columns].corr(numeric_only=True)
    heatmap = go.Figure(
        data=go.Heatmap(
            z=correlation.to_numpy(),
            x=correlation.columns,
            y=correlation.index,
            zmin=-1,
            zmax=1,
            colorscale="RdBu",
            reversescale=True,
            text=np.round(correlation.to_numpy(), 2),
            texttemplate="%{text}",
            colorbar={"title": "Pearson r"},
        )
    )
    heatmap.update_layout(title="Numeric feature correlation (pairwise available values)")
    st.plotly_chart(heatmap, use_container_width=True)

    st.subheader("Observed patterns in the selected rows")
    leading_band = filtered["MagnitudeBand"].value_counts().idxmax()
    leading_region = region_counts.iloc[0]
    largest_month = monthly.loc[monthly["Events"].idxmax()]
    st.markdown(
        f"- **Magnitude bands:** {leading_band} is the most frequent category "
        f"({filtered['MagnitudeBand'].value_counts().iloc[0]:,} events).\n"
        f"- **Regional distribution:** {leading_region['RegionGroup']} has the "
        f"largest filtered count ({int(leading_region['Events']):,}).\n"
        f"- **Monthly totals:** the highest observed month in this selection is "
        f"{largest_month['event_time_utc']:%B %Y} ({int(largest_month['Events']):,} events).\n"
        f"- **Depth:** the median observed depth is {filtered['depth'].median():.1f} km; "
        f"{shallow:.1f}% fall in the project-defined shallow band."
    )
    st.caption(
        "These are descriptive statistics for the selected USGS magnitude ≥4.5 "
        "catalog snapshot. Correlation is not causation, and event totals are "
        "not normalized rates or hazard estimates."
    )
