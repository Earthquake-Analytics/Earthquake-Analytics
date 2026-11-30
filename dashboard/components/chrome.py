from __future__ import annotations

from collections.abc import Sequence

import streamlit as st


def page_header(title: str, subtitle: str) -> None:
    st.title(title)
    st.caption(subtitle)


def metric_row(items: Sequence[tuple[str, str, str | None]]) -> None:
    columns = st.columns(len(items))
    for column, (label, value, help_text) in zip(columns, items):
        column.metric(label, value, help=help_text)


def status_badge(status: str, implemented: bool) -> None:
    color = "#13795b" if implemented else "#996515"
    background = "#e7f5ef" if implemented else "#fff4d6"
    st.markdown(
        f'<span style="display:inline-block;padding:.25rem .6rem;'
        f'border-radius:1rem;background:{background};color:{color};'
        f'font-size:.8rem;font-weight:650">{status}</span>',
        unsafe_allow_html=True,
    )


def render_svg(svg_path: str, height: int = 480) -> None:
    from pathlib import Path

    import streamlit.components.v1 as components

    path = Path(svg_path)
    if not path.is_file():
        st.warning(f"Architecture/figure asset not found: {path.name}")
        return
    try:
        svg = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        st.warning(f"Could not display {path.name}: {error}")
        return
    components.html(svg, height=height, scrolling=True)
