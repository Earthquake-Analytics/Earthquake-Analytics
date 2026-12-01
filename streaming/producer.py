from __future__ import annotations

import argparse
import json
import logging
import math
import os
import sqlite3
import time
import urllib.error
import urllib.request
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


LOGGER = logging.getLogger("usgs_producer")
SYNTHETIC_PREFIX = "SYNTHETIC-DEMO-"
DEFAULT_FEED_URL = (
    "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/4.5_day.geojson"
)


def _number(value: object, field: str, *, optional: bool = False) -> float | None:
    if value is None and optional:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"{field} must be a number") from error
    if not math.isfinite(number):
        raise ValueError(f"{field} must be finite")
    return number


def _epoch_ms(value: object, field: str) -> int:
    if isinstance(value, bool):
        raise ValueError(f"{field} must be an epoch-millisecond integer")
    try:
        result = int(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"{field} must be an epoch-millisecond integer") from error
    if result <= 0:
        raise ValueError(f"{field} must be positive")
    return result


def feature_to_record(
    feature: Mapping[str, Any], *, ingested_at_ms: int | None = None
) -> dict[str, Any]:
    properties = feature.get("properties")
    geometry = feature.get("geometry")
    if not isinstance(properties, Mapping) or not isinstance(geometry, Mapping):
        raise ValueError("feature must contain properties and geometry objects")

    event_id = feature.get("id")
    if not isinstance(event_id, str) or not event_id.strip():
        raise ValueError("feature must have a non-empty event id")

    coordinates = geometry.get("coordinates")
    if (
        not isinstance(coordinates, Sequence)
        or isinstance(coordinates, (str, bytes))
        or len(coordinates) < 3
    ):
        raise ValueError("feature geometry must contain longitude, latitude, depth")

    longitude = _number(coordinates[0], "longitude")
    latitude = _number(coordinates[1], "latitude")
    depth_km = _number(coordinates[2], "depth", optional=True)
    if not -180 <= longitude <= 180:
        raise ValueError("longitude must be between -180 and 180")
    if not -90 <= latitude <= 90:
        raise ValueError("latitude must be between -90 and 90")

    origin_time_ms = _epoch_ms(properties.get("time"), "time")
    updated_time_ms = _epoch_ms(
        properties.get("updated", origin_time_ms), "updated"
    )
    magnitude = _number(properties.get("mag"), "magnitude", optional=True)
    if ingested_at_ms is None:
        ingested_at_ms = int(time.time() * 1000)

    place = properties.get("place")
    if place is not None and not isinstance(place, str):
        raise ValueError("place must be a string or null")

    network = properties.get("net")
    source = network.strip() if isinstance(network, str) and network.strip() else "USGS"

    return {
        "event_id": event_id.strip(),
        "origin_time_ms": origin_time_ms,
        "updated_time_ms": updated_time_ms,
        "ingested_at_ms": _epoch_ms(ingested_at_ms, "ingested_at_ms"),
        "magnitude": magnitude,
        "depth_km": depth_km,
        "latitude": latitude,
        "longitude": longitude,
        "place": place,
        "source": source,
        "is_synthetic": False,
    }


def synthetic_record(event_id: str, *, now_ms: int | None = None) -> dict[str, Any]:
    if not event_id.startswith(SYNTHETIC_PREFIX):
        raise ValueError(f"synthetic event ids must start with {SYNTHETIC_PREFIX}")
    if now_ms is None:
        now_ms = int(time.time() // 3600) * 3_600_000
    ingested_at_ms = int(time.time() * 1000)
    return {
        "event_id": event_id,
        "origin_time_ms": now_ms,
        "updated_time_ms": now_ms,
        "ingested_at_ms": ingested_at_ms,
        "magnitude": 5.2,
        "depth_km": 10.0,
        "latitude": 34.05,
        "longitude": -118.25,
        "place": "Synthetic demonstration event; not a USGS observation",
        "source": "synthetic_demo",
        "is_synthetic": True,
    }


class ProducerState:
    """Persist the latest acknowledged USGS update for each event ID."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(self.path)
        self.connection.execute(
            """
            CREATE TABLE IF NOT EXISTS published_events (
                event_id TEXT PRIMARY KEY,
                updated_time_ms INTEGER NOT NULL
            )
            """
        )
        self.connection.commit()

    def needs_publish(self, event_id: str, updated_time_ms: int) -> bool:
        row = self.connection.execute(
            "SELECT updated_time_ms FROM published_events WHERE event_id = ?",
            (event_id,),
        ).fetchone()
        return row is None or updated_time_ms > row[0]

    def mark_published(self, event_id: str, updated_time_ms: int) -> None:
        self.connection.execute(
            """
            INSERT INTO published_events (event_id, updated_time_ms)
            VALUES (?, ?)
            ON CONFLICT(event_id) DO UPDATE SET
                updated_time_ms = MAX(
                    published_events.updated_time_ms,
                    excluded.updated_time_ms
                )
            """,
            (event_id, updated_time_ms),
        )
        self.connection.commit()

    def close(self) -> None:
        self.connection.close()


def fetch_geojson(url: str) -> list[Mapping[str, Any]]:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Earthquake-Analytics-Student-Project/1.0"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        document = json.load(response)
    features = document.get("features") if isinstance(document, Mapping) else None
    if not isinstance(features, list):
        raise ValueError("USGS GeoJSON response does not contain a features array")
    return [feature for feature in features if isinstance(feature, Mapping)]


def _make_producer(bootstrap_servers: str) -> Any:
    try:
        from kafka import KafkaProducer
    except ImportError as error:
        raise RuntimeError(
            "kafka-python is required; build the streaming producer image first"
        ) from error

    return KafkaProducer(
        bootstrap_servers=bootstrap_servers.split(","),
        acks="all",
        retries=5,
        max_in_flight_requests_per_connection=1,
        key_serializer=lambda value: value.encode("utf-8"),
        value_serializer=lambda value: json.dumps(
            value, separators=(",", ":"), sort_keys=True
        ).encode("utf-8"),
    )


def _publish(
    producer: Any,
    state: ProducerState,
    topic: str,
    record: Mapping[str, Any],
) -> bool:
    event_id = str(record["event_id"])
    updated_time_ms = int(record["updated_time_ms"])
    if not state.needs_publish(event_id, updated_time_ms):
        return False

    producer.send(topic, key=event_id, value=dict(record)).get(timeout=30)
    state.mark_published(event_id, updated_time_ms)
    return True


def _run_synthetic(args: argparse.Namespace) -> None:
    bootstrap_servers = os.environ.get("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
    topic = os.environ.get("KAFKA_TOPIC", "usgs.earthquakes.raw")
    state = ProducerState(os.environ.get("PRODUCER_STATE_PATH", "producer.sqlite3"))
    producer = _make_producer(bootstrap_servers)
    try:
        record = synthetic_record(args.event_id, now_ms=args.updated_time_ms)
        published = _publish(producer, state, topic, record)
        LOGGER.info(
            "%s synthetic demonstration event %s",
            "Published" if published else "Skipped duplicate",
            record["event_id"],
        )
    finally:
        producer.flush(timeout=30)
        producer.close(timeout=30)
        state.close()


def _run_live(args: argparse.Namespace) -> None:
    bootstrap_servers = os.environ.get("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
    topic = os.environ.get("KAFKA_TOPIC", "usgs.earthquakes.raw")
    feed_url = os.environ.get("USGS_FEED_URL", DEFAULT_FEED_URL)
    state_path = os.environ.get("PRODUCER_STATE_PATH", "producer.sqlite3")
    interval = int(os.environ.get("USGS_POLL_INTERVAL_SECONDS", "60"))
    if interval < 10:
        raise ValueError("USGS_POLL_INTERVAL_SECONDS must be at least 10")

    state = ProducerState(state_path)
    producer = _make_producer(bootstrap_servers)
    try:
        while True:
            try:
                features = fetch_geojson(feed_url)
            except (
                urllib.error.URLError,
                TimeoutError,
                json.JSONDecodeError,
                ValueError,
            ):
                if args.once:
                    raise
                LOGGER.exception("USGS feed request or response failed; will retry")
            else:
                published_count = 0
                for feature in features:
                    try:
                        record = feature_to_record(feature)
                    except ValueError as error:
                        LOGGER.warning("Skipping malformed USGS feature: %s", error)
                        continue
                    published_count += _publish(producer, state, topic, record)
                producer.flush(timeout=30)
                LOGGER.info(
                    "Feed features=%d newly published=%d topic=%s",
                    len(features),
                    published_count,
                    topic,
                )
            if args.once:
                return
            time.sleep(interval)
    finally:
        producer.flush(timeout=30)
        producer.close(timeout=30)
        state.close()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Publish USGS earthquake events.")
    parser.add_argument("--mode", choices=("live", "synthetic"), default="live")
    parser.add_argument(
        "--event-id",
        default=f"{SYNTHETIC_PREFIX}{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}",
        help="Synthetic event ID; must use the SYNTHETIC-DEMO- prefix.",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Poll the live feed once and exit instead of running continuously.",
    )
    parser.add_argument(
        "--updated-time-ms",
        type=int,
        help="Synthetic-only update timestamp for deterministic revision tests.",
    )
    return parser.parse_args()


def main() -> None:
    logging.basicConfig(
        level=os.environ.get("LOG_LEVEL", "INFO"),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    args = parse_args()
    if args.updated_time_ms is not None and args.mode != "synthetic":
        raise ValueError("--updated-time-ms is only valid in synthetic mode")
    if args.mode == "synthetic":
        _run_synthetic(args)
    else:
        _run_live(args)


if __name__ == "__main__":
    main()
