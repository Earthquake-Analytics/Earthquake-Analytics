from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from streaming.producer import (
    ProducerState,
    feature_to_record,
    synthetic_record,
)


class ProducerRecordTests(unittest.TestCase):
    def test_feature_maps_usgs_geojson_coordinates_and_properties(self) -> None:
        feature = {
            "id": "us123",
            "properties": {
                "time": 1_700_000_000_000,
                "updated": 1_700_000_100_000,
                "mag": 4.8,
                "place": "10 km test region",
                "net": "us",
            },
            "geometry": {"coordinates": [-122.5, 37.7, 8.2]},
        }

        record = feature_to_record(feature, ingested_at_ms=1_700_000_200_000)

        self.assertEqual(record["event_id"], "us123")
        self.assertEqual(record["longitude"], -122.5)
        self.assertEqual(record["latitude"], 37.7)
        self.assertEqual(record["depth_km"], 8.2)
        self.assertEqual(record["source"], "us")
        self.assertFalse(record["is_synthetic"])

    def test_rejects_out_of_range_coordinates(self) -> None:
        feature = {
            "id": "us123",
            "properties": {"time": 1_700_000_000_000},
            "geometry": {"coordinates": [200, 37.7, 8.2]},
        }

        with self.assertRaisesRegex(ValueError, "longitude"):
            feature_to_record(feature)

    def test_synthetic_event_is_unambiguously_labeled(self) -> None:
        record = synthetic_record(
            "SYNTHETIC-DEMO-unit-test", now_ms=1_700_000_000_000
        )

        self.assertTrue(record["is_synthetic"])
        self.assertEqual(record["source"], "synthetic_demo")
        self.assertIn("not a USGS observation", record["place"])

        with self.assertRaisesRegex(ValueError, "must start with"):
            synthetic_record("us123", now_ms=1_700_000_000_000)


class ProducerStateTests(unittest.TestCase):
    def test_only_newer_event_revisions_are_published(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            state = ProducerState(Path(temporary_directory) / "producer.sqlite3")
            try:
                self.assertTrue(state.needs_publish("us123", 200))
                state.mark_published("us123", 200)
                self.assertFalse(state.needs_publish("us123", 200))
                self.assertFalse(state.needs_publish("us123", 199))
                self.assertTrue(state.needs_publish("us123", 201))
            finally:
                state.close()


if __name__ == "__main__":
    unittest.main()
