from __future__ import annotations

import logging

import pandas as pd
import streamlit as st
from sqlalchemy import inspect, text
from sqlalchemy.exc import SQLAlchemyError

from dashboard.components.chrome import page_header
from dashboard.utils.database import (
    DatabaseConfigurationError,
    database_configuration_message,
    database_error_message,
    get_engine,
    read_only_connection,
)


LOGGER = logging.getLogger(__name__)
EXPECTED_DATABASE = "earthquake_analytics_test"
WAREHOUSE_SCHEMA = "earthquake_dw"

OLAP_QUERIES = {
    "Annual event trend": """
        SELECT d.calendar_year AS utc_year,
               SUM(f.event_count) AS events,
               AVG(f.magnitude) AS average_magnitude,
               MAX(f.magnitude) AS maximum_magnitude
        FROM earthquake_dw.fact_seismic_event AS f
        JOIN earthquake_dw.dim_date AS d ON d.date_sk = f.date_sk
        GROUP BY d.calendar_year
        ORDER BY d.calendar_year
    """,
    "Events by region and year": """
        SELECT d.calendar_year AS utc_year, r.region_name,
               SUM(f.event_count) AS events,
               AVG(f.magnitude) AS average_magnitude
        FROM earthquake_dw.fact_seismic_event AS f
        JOIN earthquake_dw.dim_date AS d ON d.date_sk = f.date_sk
        JOIN earthquake_dw.dim_region AS r ON r.region_sk = f.region_sk
        GROUP BY d.calendar_year, r.region_name
        ORDER BY d.calendar_year, events DESC
    """,
    "Magnitude-band distribution": """
        SELECT d.calendar_year AS utc_year, b.band_name AS magnitude_band,
               SUM(f.event_count) AS events
        FROM earthquake_dw.fact_seismic_event AS f
        JOIN earthquake_dw.dim_date AS d ON d.date_sk = f.date_sk
        JOIN earthquake_dw.dim_magnitude_band AS b
          ON b.magnitude_band_sk = f.magnitude_band_sk
        GROUP BY d.calendar_year, b.band_name
        ORDER BY d.calendar_year, events DESC
    """,
    "Daily regional totals": """
        SELECT d.date_value AS utc_date, r.region_name,
               f.event_count,
               f.magnitude_sum / NULLIF(f.magnitude_valid_count, 0)
                   AS average_magnitude
        FROM earthquake_dw.fact_region_daily_seismicity AS f
        JOIN earthquake_dw.dim_date AS d ON d.date_sk = f.date_sk
        JOIN earthquake_dw.dim_region AS r ON r.region_sk = f.region_sk
        ORDER BY d.date_value DESC, f.event_count DESC
        LIMIT 100
    """,
}

RELATIONSHIP_QUERY = text(
    """
    SELECT tc.table_name AS table_name,
           kcu.column_name AS column_name,
           ccu.table_name AS referenced_table,
           ccu.column_name AS referenced_column,
           tc.constraint_name AS constraint_name
    FROM information_schema.table_constraints AS tc
    JOIN information_schema.key_column_usage AS kcu
      ON tc.constraint_name = kcu.constraint_name
     AND tc.constraint_schema = kcu.constraint_schema
    JOIN information_schema.constraint_column_usage AS ccu
      ON ccu.constraint_name = tc.constraint_name
     AND ccu.constraint_schema = tc.constraint_schema
    WHERE tc.constraint_type = 'FOREIGN KEY'
      AND tc.constraint_schema = :schema_name
    ORDER BY tc.table_name, kcu.column_name
    """
)


def _read_only_status():
    with read_only_connection() as connection:
        current = connection.execute(
            text("SELECT current_database() AS database_name, version() AS server_version")
        ).mappings().one()
        if current["database_name"] != EXPECTED_DATABASE:
            raise DatabaseConfigurationError(
                f"Connected database is {current['database_name']!r}; "
                f"this dashboard only displays {EXPECTED_DATABASE!r}."
            )

        inspector = inspect(connection)
        table_names = inspector.get_table_names(schema=WAREHOUSE_SCHEMA)
        quote = connection.dialect.identifier_preparer.quote
        counts = []
        for table_name in table_names:
            safe_table = quote(table_name)
            count = connection.execute(
                text(f"SELECT COUNT(*) FROM {WAREHOUSE_SCHEMA}.{safe_table}")
            ).scalar_one()
            counts.append({"Table": table_name, "Rows": int(count)})

        relationships = pd.read_sql(
            RELATIONSHIP_QUERY,
            connection,
            params={"schema_name": WAREHOUSE_SCHEMA},
        )
    return current, pd.DataFrame(counts), relationships


def _run_olap(query_name: str) -> pd.DataFrame:
    with read_only_connection() as connection:
        current_database = connection.execute(
            text("SELECT current_database()")
        ).scalar_one()
        if current_database != EXPECTED_DATABASE:
            raise DatabaseConfigurationError(
                f"Connected database is {current_database!r}; "
                f"expected {EXPECTED_DATABASE!r}."
            )
        return pd.read_sql(text(OLAP_QUERIES[query_name]), connection)


def render() -> None:
    page_header(
        "Database and OLAP",
        "Optional connection to the existing PostgreSQL test warehouse. "
        "Every dashboard query runs in a read-only transaction.",
    )
    st.info(
        f"Target database: `{EXPECTED_DATABASE}` · schema: `{WAREHOUSE_SCHEMA}`. "
        "This page performs SELECT/metadata queries only; it does not create, "
        "load, update, or delete database objects."
    )

    configuration_message = database_configuration_message()
    if configuration_message:
        st.warning("PostgreSQL is not configured for this dashboard.")
        st.code(configuration_message)
        st.markdown(
            "Copy `.env.example` to `.env`, enter the local database settings, "
            "and restart Streamlit. The password stays in the ignored local "
            "`.env` file and is never displayed."
        )
        return

    try:
        current, counts, relationships = _read_only_status()
    except (DatabaseConfigurationError, SQLAlchemyError) as error:
        LOGGER.warning("Read-only PostgreSQL overview failed (%s).", type(error).__name__)
        st.error(database_error_message(error))
        return

    st.success(f"Read-only connection verified · {current['database_name']}")
    st.caption(current["server_version"])
    st.subheader("Warehouse table counts")
    if counts.empty:
        st.warning(f"No tables were found in schema {WAREHOUSE_SCHEMA!r}.")
    else:
        fact_names = {
            "fact_seismic_event",
            "fact_region_daily_seismicity",
        }
        counts["Role"] = counts["Table"].map(
            lambda name: "Fact" if name in fact_names else "Dimension / support"
        )
        st.dataframe(
            counts.sort_values(["Role", "Table"]),
            hide_index=True,
            use_container_width=True,
        )
        facts = counts[counts["Table"].isin(fact_names)]
        if len(facts) == 2:
            event_count = facts.loc[facts["Table"].eq("fact_seismic_event"), "Rows"].iloc[0]
            daily_count = facts.loc[facts["Table"].eq("fact_region_daily_seismicity"), "Rows"].iloc[0]
            st.caption(
                f"Event fact rows: {event_count:,} · sparse Region × UTC Date rows: {daily_count:,}"
            )

    st.subheader("Schema relationships")
    if relationships.empty:
        st.warning("No foreign-key relationships were returned for this schema.")
    else:
        st.dataframe(relationships, hide_index=True, use_container_width=True)

    st.subheader("Read-only OLAP examples")
    query_name = st.selectbox("Choose a project OLAP query", list(OLAP_QUERIES))
    with st.expander("SQL used"):
        st.code(OLAP_QUERIES[query_name].strip(), language="sql")
    if st.button("Run selected read-only query", type="primary"):
        try:
            result = _run_olap(query_name)
        except (DatabaseConfigurationError, SQLAlchemyError) as error:
            LOGGER.warning("Read-only OLAP query failed (%s).", type(error).__name__)
            st.error(database_error_message(error))
        else:
            st.dataframe(result, hide_index=True, use_container_width=True)
            st.caption(f"Rows returned: {len(result):,}")

    with st.expander("Warehouse grain and safe aggregation"):
        st.write(
            "`fact_seismic_event` is one current row per USGS event ID. "
            "`fact_region_daily_seismicity` is one observed region × UTC date "
            "group. Do not join the two facts to count events. Magnitude and "
            "depth are non-additive; daily average magnitude must be weighted "
            "using its sum and valid-count columns."
        )
