from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

import streamlit as st
from dotenv import load_dotenv
from sqlalchemy import Connection, create_engine, text
from sqlalchemy.engine import Engine, URL, make_url
from sqlalchemy.exc import SQLAlchemyError


PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env", override=False)


class DatabaseConfigurationError(ValueError):
    """Raised when local read-only database configuration is incomplete."""


def _database_url() -> URL | str:
    configured_url = os.getenv("DATABASE_URL", "").strip()
    if configured_url:
        try:
            url = make_url(configured_url)
        except SQLAlchemyError as error:
            raise DatabaseConfigurationError(
                "DATABASE_URL is not a valid SQLAlchemy database URL."
            ) from error
        if url.drivername == "postgresql":
            url = url.set(drivername="postgresql+psycopg")
        if url.drivername != "postgresql+psycopg":
            raise DatabaseConfigurationError(
                "DATABASE_URL must use PostgreSQL with the installed psycopg driver."
            )
        return url

    host = os.getenv("PGHOST", "").strip()
    database = os.getenv("PGDATABASE", "").strip()
    username = os.getenv("PGUSER", "").strip()
    missing = [
        name
        for name, value in (
            ("PGHOST", host),
            ("PGDATABASE", database),
            ("PGUSER", username),
        )
        if not value
    ]
    if missing:
        raise DatabaseConfigurationError(
            "Set " + ", ".join(missing) + " in your local .env or environment."
        )

    try:
        port = int(os.getenv("PGPORT", "5432"))
    except ValueError as error:
        raise DatabaseConfigurationError("PGPORT must be an integer.") from error
    if not 1 <= port <= 65535:
        raise DatabaseConfigurationError("PGPORT must be between 1 and 65535.")

    return URL.create(
        "postgresql+psycopg",
        username=username,
        password=os.getenv("PGPASSWORD") or None,
        host=host,
        port=port,
        database=database,
    )


@st.cache_resource(show_spinner=False)
def get_engine() -> Engine:
    url = _database_url()
    return create_engine(
        url,
        pool_pre_ping=True,
        connect_args={"options": "-c default_transaction_read_only=on"},
    )


@contextmanager
def read_only_connection() -> Iterator[Connection]:
    engine = get_engine()
    with engine.connect() as connection:
        with connection.begin():
            connection.execute(text("SET TRANSACTION READ ONLY"))
            yield connection


def database_configuration_message() -> str | None:
    try:
        _database_url()
    except DatabaseConfigurationError as error:
        return str(error)
    return None


def database_error_message(error: Exception) -> str:
    if isinstance(error, DatabaseConfigurationError):
        return str(error)
    if isinstance(error, SQLAlchemyError):
        return (
            "PostgreSQL could not complete this read-only request "
            f"({type(error).__name__}). Check that the local server is running, "
            "the credentials are valid, and earthquake_analytics_test is available. "
            "Connection details are omitted to avoid exposing credentials."
        )
    return f"The database request failed ({type(error).__name__})."
