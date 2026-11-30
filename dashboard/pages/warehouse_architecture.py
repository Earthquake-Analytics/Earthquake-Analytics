from __future__ import annotations

import streamlit as st

from dashboard.components.chrome import (
    page_header,
    render_svg,
    section_heading,
    status_badge,
)
from dashboard.utils.data import PROJECT_ROOT


def _architecture_card(
    title: str,
    subtitle: str,
    diagram: str,
    height: int,
    implemented: bool,
    sections: list[tuple[str, str]],
) -> None:
    with st.container(border=True):
        title_col, badge_col = st.columns([4, 1])
        with title_col:
            st.subheader(title)
            st.caption(subtitle)
        with badge_col:
            st.write("")
            status_badge("Implemented" if implemented else "Proposed / Pending", implemented)

        render_svg(str(PROJECT_ROOT / "diagrams" / diagram), height=height)

        for heading, description in sections:
            with st.expander(heading):
                st.write(description)


def render() -> None:
    page_header(
        "Data Warehouse Architecture",
        "Compare the implemented PostgreSQL batch warehouse with the documented distributed "
        "and real-time streaming expansion proposals.",
        eyebrow="Warehouse & Systems Design",
    )

    st.warning(
        "Only the traditional batch warehouse is implemented and reconciled. "
        "Distributed and real-time components below are architectural proposals; "
        "their services, performance, and data flows have not been run or measured."
    )

    tabs = st.tabs(
        ["A · Traditional Batch", "B · Distributed Batch", "C · Real-Time Streaming"]
    )
    with tabs[0]:
        _architecture_card(
            "A. Traditional Batch Data Warehouse",
            "Implemented path: USGS catalog → extraction/curation → PostgreSQL → OLAP → reporting.",
            "part_j_batch_architecture.svg",
            470,
            True,
            [
                (
                    "ETL: Extraction",
                    "The downloader queries the USGS FDSN Event Web Service for the "
                    "global 2024–2025 UTC window and magnitude ≥4.5, checks expected "
                    "counts, validates the response, and stores the raw CSV and metadata.",
                ),
                (
                    "ETL: Transformation and Staging",
                    "Python profiling/cleaning writes a separate cleaned CSV. PostgreSQL "
                    "staging keeps source values as text until validation and typed "
                    "warehouse loading; audit and event revision history support lineage.",
                ),
                (
                    "ETL: Loading and Dimensional Model",
                    "The SQL load scripts populate conformed dimensions, an event-grain "
                    "fact (one current row per USGS ID), and a sparse Region × UTC Date "
                    "daily fact. The load/aggregate refresh is transactional.",
                ),
                (
                    "OLAP and Reporting",
                    "Read-only SQL provides annual/monthly trends, drill-downs, and "
                    "slices/dices. Ten existing CSV exports and a PDF summary support "
                    "Power BI preparation. A Power BI .pbix has not been built or tested.",
                ),
            ],
        )
        st.success(
            "Documented initial snapshot: 14,957 event rows, 1,709 observed "
            "region-date rows, and zero recorded aggregate mismatches."
        )

    with tabs[1]:
        _architecture_card(
            "B. Distributed Batch Warehouse",
            "Proposed scale-out option: partitioned ingestion → Spark → distributed storage/serving → OLAP.",
            "part_j_distributed_architecture.svg",
            470,
            False,
            [
                (
                    "Distributed Processing",
                    "A future Apache Spark job could process date- or region-partitioned "
                    "catalog extracts in parallel, validate schemas, deduplicate event "
                    "IDs, and build partitioned aggregates. No Spark job or cluster is "
                    "present in this project.",
                ),
                (
                    "Partitioning and PostgreSQL/Citus",
                    "The existing PostgreSQL warehouse remains the implemented system. "
                    "Citus could be evaluated as a PostgreSQL scale-out option, but no "
                    "Citus extension, distributed table, partitioning configuration, "
                    "or benchmark is documented as deployed.",
                ),
                (
                    "Storage and Serving",
                    "The checked-in proposal uses partitioned files/object storage and "
                    "ClickHouse serving tables, with Grafana or Power BI for reporting. "
                    "These are proposed components, not installed or tested project services.",
                ),
            ],
        )

    with tabs[2]:
        _architecture_card(
            "C. Real-Time Streaming Warehouse",
            "Proposed freshness-oriented path: event source → Kafka → Spark Structured Streaming → serving and monitoring.",
            "part_j_streaming_architecture.svg",
            470,
            False,
            [
                (
                    "Producer and Broker",
                    "A future producer would publish new or updated USGS event messages "
                    "to durable Kafka topics, keyed by event ID, with retention and "
                    "replay. A Spark Structured Streaming consumer would subscribe to "
                    "the topics and process records. No producer, broker, topic, or "
                    "consumer is implemented.",
                ),
                (
                    "Stream Processing",
                    "Spark Structured Streaming could validate events, use event-time "
                    "windows, checkpoint progress, and produce aggregates. Duplicate, "
                    "late, and revised catalog records would need explicit idempotency "
                    "and reconciliation rules.",
                ),
                (
                    "Serving and Dashboards",
                    "The design proposes ClickHouse for recent analytics, PostgreSQL "
                    "for warehouse history, and Grafana for operational freshness/lag "
                    "monitoring. These services and dashboards are pending; no latency "
                    "or throughput results exist.",
                ),
            ],
        )

    st.write("")
    section_heading(
        "Implementation Status",
        "Current readiness of warehouse, ETL, BI, and proposed scale-out components.",
    )
    st.dataframe(
        [
            {"Component": "USGS batch extraction and curation", "Status": "Implemented"},
            {"Component": "PostgreSQL staging, dimensions, and fact tables", "Status": "Implemented"},
            {"Component": "SQL ETL audit, validation, and OLAP exports", "Status": "Implemented"},
            {"Component": "Power BI dashboard", "Status": "Documentation/exports only; .pbix unverified"},
            {"Component": "Spark distributed processing / Citus scale-out", "Status": "Proposed; not implemented"},
            {"Component": "Kafka / Spark Structured Streaming", "Status": "Proposed; not implemented"},
            {"Component": "ClickHouse / Grafana streaming dashboards", "Status": "Proposed; not implemented"},
        ],
        hide_index=True,
        width="stretch",
    )

    with st.expander("Architecture recommendation recorded in the project"):
        st.write(
            "The architecture evaluation recommends retaining the measured "
            "PostgreSQL batch design at the current 14,957-event scale. Consider "
            "distributed processing only after measuring a sustained volume or "
            "runtime bottleneck; add streaming only when an explicit freshness "
            "requirement justifies its additional operational complexity."
        )
