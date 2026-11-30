from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

st.set_page_config(
    page_title="Earthquake Analytics | Project Demonstration",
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
    :root { color-scheme: light; }
    .stApp { background: #f7f9fc; color: #17243b; }
    [data-testid="stSidebar"] { background: #eef3f8; }
    [data-testid="stMetric"] {
        background: #ffffff; border: 1px solid #e1e8f0;
        border-radius: 12px; padding: 1rem 1.1rem;
        box-shadow: 0 2px 8px rgba(23, 36, 59, .04);
    }
    h1, h2, h3 { color: #17324d; letter-spacing: -.02em; }
    div[data-testid="stDataFrame"] { border: 1px solid #e1e8f0; border-radius: 8px; }
    </style>
    """,
    unsafe_allow_html=True,
)

st.sidebar.markdown("## 🌍 Earthquake Analytics")
st.sidebar.caption("Project demonstration dashboard")
st.sidebar.divider()
st.sidebar.caption("2024–2025 USGS catalog · Batch warehouse")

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

st.navigation(pages, position="sidebar").run()
