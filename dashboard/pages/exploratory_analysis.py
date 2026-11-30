from __future__ import annotations

import calendar

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from dashboard.components.chrome import (
    metric_row,
    page_header,
    section_heading,
    style_plotly_figure,
)
from dashboard.utils.data import load_page_data


def render() -> None:
    page_header(
        "Exploratory Data Analysis",
        "Interactive views query the existing cleaned USGS catalog. Filters below "
        "update all charts, metrics, and observed patterns on this page.",
        eyebrow="Interactive Catalog Exploration",
    )
    frame = load_page_data()
    if frame is None:
        return

    with st.container(border=True):
        filter_years, filter_regions = st.columns(2, gap="large")
        years = sorted(frame["event_year_utc"].dropna().astype(int).unique().tolist())
        regions = sorted(frame["RegionGroup"].dropna().astype(str).unique().tolist())
        selected_years = filter_years.multiselect(
            "UTC year", years, default=years, key="eda_years"
        )
        selected_regions = filter_regions.multiselect(
            "Project region", regions, default=regions, key="eda_regions"
        )

    filtered = frame[
        frame["event_year_utc"].isin(selected_years)
        & frame["RegionGroup"].astype(str).isin(selected_regions)
    ].copy()
    if filtered.empty:
        st.warning("These filters do not match any catalog rows.")
        return

    total = len(filtered)
    shallow = filtered["DepthBand"].eq("Shallow (<70 km)").mean() * 100
    st.write("")
    metric_row(
        [
            ("Filtered Events", f"{total:,}", "Catalog records matching selected year and region filters."),
            ("Mean Magnitude", f"{filtered['mag'].mean():.3f}", "Arithmetic mean across filtered events."),
            ("Median Depth", f"{filtered['depth'].median():.1f} km", "Observed median hypocentral depth."),
            ("Shallow Events", f"{shallow:.1f}%", "Project-defined depth below 70 km."),
        ]
    )

    st.write("")
    row_one_left, row_one_right = st.columns(2, gap="large")
    with row_one_left:
        with st.container(border=True):
            mag_fig = style_plotly_figure(
                px.histogram(
                    filtered,
                    x="mag",
                    nbins=36,
                    color_discrete_sequence=["#2563eb"],
                    title="Magnitude distribution",
                    labels={"mag": "Magnitude", "count": "Events"},
                ),
                height=370,
            )
            st.plotly_chart(mag_fig, width="stretch")

    with row_one_right:
        with st.container(border=True):
            depth_fig = style_plotly_figure(
                px.histogram(
                    filtered,
                    x="depth",
                    nbins=40,
                    color_discrete_sequence=["#0d9488"],
                    title="Earthquake depth distribution",
                    labels={"depth": "Depth (km)", "count": "Events"},
                ),
                height=370,
            )
            st.plotly_chart(depth_fig, width="stretch")

    monthly = (
        filtered.set_index("event_time_utc")
        .resample("MS")
        .size()
        .rename("Events")
        .reset_index()
    )
    monthly["UTC month"] = monthly["event_time_utc"].dt.strftime("%Y-%m")

    year_month_left, year_month_right = st.columns(2, gap="large")
    with year_month_left:
        with st.container(border=True):
            time_fig = style_plotly_figure(
                px.line(
                    monthly,
                    x="event_time_utc",
                    y="Events",
                    markers=True,
                    title="Events over time (monthly, UTC)",
                    labels={"event_time_utc": "Month", "Events": "Catalog events"},
                ),
                height=370,
            )
            st.plotly_chart(time_fig, width="stretch")

    with year_month_right:
        with st.container(border=True):
            by_year = (
                filtered.groupby("event_year_utc", as_index=False)
                .agg(Events=("mag", "size"), Mean_magnitude=("mag", "mean"))
            )
            by_year["UTC year"] = by_year["event_year_utc"].astype(str)
            year_fig = style_plotly_figure(
                px.bar(
                    by_year,
                    x="UTC year",
                    y="Events",
                    color="UTC year",
                    title="Year-wise event comparison",
                ),
                height=370,
            )
            year_fig.update_layout(showlegend=False)
            st.plotly_chart(year_fig, width="stretch")

    month_counts = (
        filtered.groupby(["event_year_utc", "event_month_utc"])
        .size()
        .rename("Events")
        .reset_index()
    )
    month_counts["Month"] = month_counts["event_month_utc"].map(
        lambda value: calendar.month_abbr[int(value)]
    )
    month_counts["UTC year"] = month_counts["event_year_utc"].astype(str)
    with st.container(border=True):
        monthly_pattern_fig = style_plotly_figure(
            px.line(
                month_counts,
                x="Month",
                y="Events",
                color="UTC year",
                markers=True,
                category_orders={"Month": list(calendar.month_abbr)[1:]},
                title="Monthly pattern by year",
            ),
            height=380,
        )
        st.plotly_chart(monthly_pattern_fig, width="stretch")

    region_counts = (
        filtered.groupby("RegionGroup", as_index=False)
        .agg(Events=("mag", "size"), Mean_magnitude=("mag", "mean"))
        .sort_values("Events", ascending=False)
    )
    region_left, region_right = st.columns([0.85, 1.15], gap="large")
    with region_left:
        with st.container(border=True):
            reg_fig = style_plotly_figure(
                px.bar(
                    region_counts,
                    x="Events",
                    y="RegionGroup",
                    orientation="h",
                    color="RegionGroup",
                    title="Regional event counts",
                    labels={"RegionGroup": "Project-defined region"},
                ),
                height=420,
            )
            reg_fig.update_layout(showlegend=False)
            st.plotly_chart(reg_fig, width="stretch")

    with region_right:
        with st.container(border=True):
            map_frame = filtered
            if len(map_frame) > 5000:
                map_frame = map_frame.sample(n=5000, random_state=42)
            geo_fig = style_plotly_figure(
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
                    labels={
                        "longitude": "Longitude",
                        "latitude": "Latitude",
                        "RegionGroup": "Project region",
                    },
                ),
                height=420,
            )
            geo_fig.update_geos(
                showland=True,
                landcolor="#f1f5f9",
                showocean=True,
                oceancolor="#e8f1fb",
                showcountries=True,
                countrycolor="#cbd5e1",
                coastlinecolor="#94a3b8",
            )
            st.plotly_chart(geo_fig, width="stretch")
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
    with st.container(border=True):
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
        style_plotly_figure(heatmap, height=440)
        st.plotly_chart(heatmap, width="stretch")

    st.write("")
    section_heading("Observed Patterns in Selected Rows")
    leading_band = filtered["MagnitudeBand"].value_counts().idxmax()
    leading_region = region_counts.iloc[0]
    largest_month = monthly.loc[monthly["Events"].idxmax()]
    with st.container(border=True):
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
