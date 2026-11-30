from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

st.set_page_config(
    page_title="Earthquake Analytics | Enterprise Dashboard",
    page_icon="🌍",
    layout="wide",
    initial_sidebar_state="expanded",
)

from dashboard.pages import (  # noqa: E402
    data_mining,
    decision_tree,
    exploratory_analysis,
    project_overview,
    project_viva,
    regression_analysis,
    warehouse_architecture,
)


st.markdown(
    """
    <style>
    /* --- Global Design System --- */
    .stApp {
        background-color: #f4f6fa;
        color: #0f172a;
        font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    }

    [data-testid="stMainBlockContainer"] {
        padding-top: 4.25rem;
        padding-bottom: 3rem;
        max-width: 1360px;
    }

    [data-testid="stHeader"] {
        background-color: rgba(244, 246, 250, 0.9);
        backdrop-filter: blur(6px);
        border-bottom: 1px solid #e2e8f0;
    }

    /* Typography hierarchy */
    h1 {
        color: #0f213a !important;
        font-weight: 700 !important;
        letter-spacing: -0.025em !important;
        margin-bottom: 0.25rem !important;
    }

    h2, h3, h4 {
        color: #0f213a !important;
        font-weight: 650 !important;
        letter-spacing: -0.015em !important;
    }

    .ea-eyebrow {
        color: #2563eb;
        font-size: 0.78rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.08em;
        margin-bottom: 0.2rem;
    }

    .ea-subtitle {
        color: #475569;
        font-size: 1.02rem;
        line-height: 1.5;
        margin-top: 0.1rem;
        margin-bottom: 0.5rem;
    }

    [data-testid="stCaptionContainer"],
    [data-testid="stCaptionContainer"] p {
        color: #475569 !important;
        font-size: 0.875rem !important;
    }

    hr {
        border-color: #dce3ec !important;
        margin-top: 0.9rem !important;
        margin-bottom: 1.35rem !important;
    }

    /* --- Dark Navy Sidebar --- */
    [data-testid="stSidebar"] {
        background-color: #0f213a !important;
        border-right: 1px solid #1e3a5f;
    }

    [data-testid="stSidebar"] [data-testid="stSidebarUserContent"] {
        padding-top: 0.5rem;
    }

    [data-testid="stSidebarCollapseButton"] button,
    [data-testid="stSidebarCollapseButton"] svg {
        color: #e2e8f0 !important;
        fill: currentColor;
    }

    [data-testid="stSidebar"] hr {
        border-color: rgba(148, 163, 184, 0.28) !important;
        margin: 0.85rem 0 !important;
    }

    [data-testid="stSidebarNavSeparator"] {
        border-bottom: 1px solid rgba(148, 163, 184, 0.26) !important;
        margin: 0.65rem 0.75rem !important;
    }

    .ea-sidebar-brand {
        padding: 0.25rem 0.25rem 0.4rem 0.25rem;
    }

    .ea-sidebar-title {
        color: #ffffff;
        font-size: 1.15rem;
        font-weight: 700;
        line-height: 1.3;
        margin: 0 0 0.25rem 0;
        letter-spacing: -0.01em;
    }

    .ea-sidebar-desc {
        color: #cbd5e1;
        font-size: 0.84rem;
        line-height: 1.45;
        margin: 0;
    }

    .ea-sidebar-section {
        color: #93c5fd;
        font-size: 0.72rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.08em;
        padding: 0.25rem 0.25rem 0.1rem 0.25rem;
        margin: 0;
    }

    .ea-sidebar-meta {
        background-color: rgba(255, 255, 255, 0.06);
        border: 1px solid rgba(148, 163, 184, 0.24);
        border-radius: 8px;
        padding: 0.75rem 0.85rem;
        color: #e2e8f0;
        font-size: 0.81rem;
        line-height: 1.5;
    }

    .ea-sidebar-meta strong {
        color: #ffffff;
        display: block;
        margin-bottom: 0.2rem;
        font-size: 0.82rem;
    }

    /* Sidebar navigation items */
    [data-testid="stSidebarNav"] {
        padding-top: 0.75rem;
    }

    [data-testid="stSidebarNavItems"] {
        padding-top: 0.25rem;
        padding-bottom: 0.25rem;
    }

    [data-testid="stSidebarNavLink"] {
        margin: 0.2rem 0.65rem !important;
        padding: 0.55rem 0.8rem !important;
        border-radius: 8px !important;
        border-left: 3px solid transparent;
        transition: background-color 0.15s ease, border-color 0.15s ease;
    }

    [data-testid="stSidebarNavLink"] span,
    [data-testid="stSidebarNavLink"] p,
    [data-testid="stSidebarNavLink"] [data-testid="stIconMaterial"] {
        color: #e2e8f0 !important;
        font-weight: 500 !important;
        font-size: 0.92rem !important;
    }

    [data-testid="stSidebarNavLink"]:hover {
        background-color: rgba(59, 130, 246, 0.18) !important;
    }

    [data-testid="stSidebarNavLink"]:hover span,
    [data-testid="stSidebarNavLink"]:hover p,
    [data-testid="stSidebarNavLink"]:hover [data-testid="stIconMaterial"] {
        color: #ffffff !important;
    }

    [data-testid="stSidebarNavLink"][aria-current="page"] {
        background-color: rgba(37, 99, 235, 0.34) !important;
        border-left: 3px solid #60a5fa !important;
    }

    [data-testid="stSidebarNavLink"][aria-current="page"] span,
    [data-testid="stSidebarNavLink"][aria-current="page"] p,
    [data-testid="stSidebarNavLink"][aria-current="page"] [data-testid="stIconMaterial"] {
        color: #ffffff !important;
        font-weight: 650 !important;
    }

    /* --- Enterprise Cards, Metrics, Tables, Expanders, Tabs --- */
    [data-testid="stMetric"] {
        background-color: #ffffff;
        border: 1px solid #dce3ec;
        border-top: 3px solid #2563eb;
        border-radius: 10px;
        padding: 1rem 1.15rem;
        box-shadow: 0 1px 3px rgba(15, 23, 42, 0.05), 0 4px 12px rgba(15, 23, 42, 0.03);
    }

    [data-testid="stMetricLabel"],
    [data-testid="stMetricLabel"] p {
        color: #475569 !important;
        font-size: 0.84rem !important;
        font-weight: 600 !important;
    }

    [data-testid="stMetricValue"] {
        color: #0f213a !important;
        font-weight: 700 !important;
        font-size: 1.65rem !important;
    }

    [data-testid="stVerticalBlockBorderWrapper"] {
        background-color: #ffffff;
        border-color: #dce3ec !important;
        border-radius: 10px !important;
        box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
    }

    [data-testid="stExpander"] {
        background-color: #ffffff;
        border: 1px solid #dce3ec !important;
        border-radius: 10px !important;
        box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
    }

    [data-testid="stExpander"] summary p {
        color: #0f213a !important;
        font-weight: 600 !important;
    }

    [data-testid="stDataFrame"] {
        background-color: #ffffff;
        border: 1px solid #dce3ec;
        border-radius: 10px;
        overflow: hidden;
    }

    [data-testid="stTabs"] [role="tablist"] {
        gap: 0.4rem;
        border-bottom: 1px solid #dce3ec;
    }

    [data-testid="stTabs"] [role="tab"] {
        color: #475569;
        font-weight: 600;
        padding: 0.55rem 0.95rem;
    }

    [data-testid="stTabs"] [role="tab"][aria-selected="true"] {
        color: #1d4ed8;
    }

    .ea-diagram-frame {
        background-color: #ffffff;
        border: 1px solid #dce3ec;
        border-radius: 10px;
        padding: 0.85rem;
        box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
        margin: 0.25rem 0 0.75rem 0;
    }

    .ea-card-title {
        color: #0f213a;
        font-size: 1.05rem;
        font-weight: 700;
        margin: 0 0 0.45rem 0;
    }

    .ea-kv-row {
        display: flex;
        justify-content: space-between;
        gap: 1rem;
        padding: 0.42rem 0;
        border-bottom: 1px solid #eef2f6;
        font-size: 0.9rem;
    }

    .ea-kv-row:last-child {
        border-bottom: none;
    }

    .ea-kv-label {
        color: #475569;
        font-weight: 500;
    }

    .ea-kv-value {
        color: #0f213a;
        font-weight: 600;
        text-align: right;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

pages = [
    st.Page(
        project_overview.render,
        title="Project Overview",
        icon=":material/home:",
        url_path="project-overview",
        default=True,
    ),
    st.Page(
        warehouse_architecture.render,
        title="Data Warehouse",
        icon=":material/schema:",
        url_path="data-warehouse",
    ),
    st.Page(
        data_mining.render,
        title="Data Mining",
        icon=":material/hub:",
        url_path="data-mining",
    ),
    st.Page(
        decision_tree.render,
        title="Decision Tree Explorer",
        icon=":material/account_tree:",
        url_path="decision-tree",
    ),
    st.Page(
        regression_analysis.render,
        title="Regression Analysis",
        icon=":material/show_chart:",
        url_path="regression-analysis",
    ),
    st.Page(
        exploratory_analysis.render,
        title="Exploratory Analysis",
        icon=":material/insights:",
        url_path="exploratory-analysis",
    ),
    st.Page(
        project_viva.render,
        title="Project Explanation & Viva",
        icon=":material/school:",
        url_path="project-viva",
    ),
]

current_page = st.navigation(pages, position="sidebar")

with st.sidebar:
    st.divider()
    st.markdown(
        """
        <div class="ea-sidebar-brand">
            <p class="ea-sidebar-title">🌍 Earthquake Analytics</p>
            <p class="ea-sidebar-desc">
                Seismic catalog curation, PostgreSQL batch warehouse, OLAP reporting, and exploratory ML.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.markdown(
        """
        <div class="ea-sidebar-meta">
            <strong>Catalog Scope</strong>
            2024–2025 UTC · USGS FDSN (M ≥ 4.5)<br/>
            14,957 curated seismic events · Batch DW
        </div>
        """,
        unsafe_allow_html=True,
    )

current_page.run()
