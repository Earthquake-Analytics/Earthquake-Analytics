from __future__ import annotations

import base64
from collections.abc import Sequence
from pathlib import Path

import plotly.graph_objects as go
import streamlit as st


ENTERPRISE_PALETTE = [
    "#1e3a8a",
    "#2563eb",
    "#0284c7",
    "#0d9488",
    "#64748b",
    "#4f46e5",
]


def page_header(title: str, subtitle: str, eyebrow: str | None = None) -> None:
    """Render a consistent enterprise page title block."""
    if eyebrow:
        st.markdown(f'<p class="ea-eyebrow">{eyebrow}</p>', unsafe_allow_html=True)
    st.title(title)
    st.markdown(f'<p class="ea-subtitle">{subtitle}</p>', unsafe_allow_html=True)
    st.divider()


def section_heading(title: str, subtitle: str | None = None) -> None:
    """Render a section heading with an optional muted description."""
    st.subheader(title)
    if subtitle:
        st.caption(subtitle)


def metric_row(items: Sequence[tuple[str, str, str | None]]) -> None:
    """Render an evenly spaced row of KPI cards."""
    columns = st.columns(len(items))
    for column, (label, value, help_text) in zip(columns, items):
        column.metric(label, value, help=help_text)


def status_badge(status: str, implemented: bool) -> None:
    """Render an inline implementation-status pill badge."""
    if implemented:
        color = "#065f46"
        background = "#d1fae5"
        border = "#a7f3d0"
    else:
        color = "#92400e"
        background = "#fef3c7"
        border = "#fde68a"
    st.markdown(
        f'<span style="display:inline-block;padding:0.25rem 0.7rem;'
        f"border-radius:999px;background:{background};color:{color};"
        f"border:1px solid {border};font-size:0.78rem;font-weight:600;"
        f'letter-spacing:0.01em;">{status}</span>',
        unsafe_allow_html=True,
    )


def style_plotly_figure(fig: go.Figure, height: int | None = None) -> go.Figure:
    """Apply consistent enterprise colors, typography, and grid styling to Plotly charts."""
    layout_updates: dict[str, object] = {
        "template": "plotly_white",
        "paper_bgcolor": "rgba(0,0,0,0)",
        "plot_bgcolor": "#ffffff",
        "font": {
            "family": "Inter, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif",
            "color": "#1e293b",
            "size": 12,
        },
        "title": {
            "font": {"color": "#0f213a", "size": 15},
            "x": 0.0,
            "xanchor": "left",
        },
        "colorway": ENTERPRISE_PALETTE,
        "margin": {"l": 24, "r": 20, "t": 52, "b": 28},
        "legend": {
            "bgcolor": "rgba(255,255,255,0.85)",
            "bordercolor": "#e2e8f0",
            "borderwidth": 1,
            "font": {"size": 11, "color": "#334155"},
        },
        "hoverlabel": {
            "bgcolor": "#0f213a",
            "font_color": "#ffffff",
            "bordercolor": "#2563eb",
        },
    }
    if height is not None:
        layout_updates["height"] = height
    fig.update_layout(**layout_updates)
    fig.update_xaxes(
        showgrid=False,
        linecolor="#cbd5e1",
        tickfont={"color": "#475569", "size": 11},
        title_font={"color": "#334155", "size": 12},
    )
    fig.update_yaxes(
        gridcolor="#eef2f6",
        zerolinecolor="#cbd5e1",
        tickfont={"color": "#475569", "size": 11},
        title_font={"color": "#334155", "size": 12},
    )
    return fig


def render_svg(svg_path: str, height: int = 480, caption: str | None = None) -> None:
    """Render an SVG responsively inside a framed card without nested scrollbars."""
    del height  # Preserved for backward signature compatibility; image scales responsively.
    path = Path(svg_path)
    if not path.is_file():
        st.warning(f"Architecture/figure asset not found: {path.name}")
        return
    try:
        svg_bytes = path.read_bytes()
    except OSError as error:
        st.warning(f"Could not display {path.name}: {error}")
        return

    encoded = base64.b64encode(svg_bytes).decode("ascii")
    alt_text = path.stem.replace("_", " ")
    st.markdown(
        f'<div class="ea-diagram-frame">'
        f'<img src="data:image/svg+xml;base64,{encoded}" alt="{alt_text}" '
        f'style="width:100%;height:auto;display:block;border-radius:6px;" />'
        f"</div>",
        unsafe_allow_html=True,
    )
    if caption:
        st.caption(caption)
