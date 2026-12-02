"""Demand artifact checks and the historical forecast route over real HTTP."""

import hashlib
import json
import os
import tempfile
import threading
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError
from urllib.request import urlopen

try:
    import fastapi  # noqa: F401
    import uvicorn
except ImportError as error:
    raise unittest.SkipTest(
        "FastAPI is not installed; see docs/handoffs/demand-api.md"
    ) from error

import pyarrow as pa
import pyarrow.parquet as pq

from taxi_intelligence.serving import demand_app
from taxi_intelligence.serving.demand_results import (
    PATH_ENV,
    SCHEMA,
    DemandArtifactError,
    load_comparison,
)

HOUR = datetime(2024, 1, 25, 19)
# Invented fixture values, deliberately unlike the published artifact.
ROW = {
    "zone_id": 7,
    "target_hour": HOUR,
    "actual_pickup_count": 0,
    "complete_prediction": 1.0000000000000002,
    "spread_prediction": 2.5,
    "concentrated_prediction": 1 / 3,
    "weekly_prediction": 0,
    "spread_fallback_prediction": 0.0,
    "concentrated_fallback_prediction": 1 / 3,
    "complete_previous_count": 4,
    "spread_previous_count": 3,
    "concentrated_previous_count": 4,
    "spread_flag": True,
    "concentrated_flag": False,
    "affected": True,
    "exclusion_reason": None,
}


def write_batch(root, rows, schema=SCHEMA):
    folder = Path(root) / "comparison"
    folder.mkdir(parents=True)
    part = folder / "part-00000.parquet"
    pq.write_table(pa.Table.from_pylist(rows, schema=schema), part)
    report = {
        "report_version": 1,
        "paired_keys": len(rows),
        "scored_keys": len(rows),
        "output_relative_paths": {"comparison": "x/batch=fixture/comparison"},
        "inventory": {
            "comparison/part-00000.parquet": {
                "bytes": part.stat().st_size,
                "sha256": hashlib.sha256(part.read_bytes()).hexdigest(),
            }
        },
    }
    marker = Path(root) / "report.json"
    marker.write_text(json.dumps(report), encoding="utf-8")
    return folder, hashlib.sha256(marker.read_bytes()).hexdigest()


class DemandArtifactTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def test_missing_artifact_and_report_fail_clearly(self):
        with self.assertRaisesRegex(DemandArtifactError, "directory not found"):
            load_comparison(self.root / "absent" / "comparison")
        (self.root / "comparison").mkdir()
        with self.assertRaisesRegex(DemandArtifactError, "report not found"):
            load_comparison(self.root / "comparison")
        with (
            mock.patch.dict(os.environ, {PATH_ENV: str(self.root / "nowhere")}),
            self.assertLogs(level="ERROR") as logs,
        ):
            self.assertEqual(demand_app.main([]), 1)
        self.assertIn("missing or invalid", logs.output[0])

    def test_checksum_and_inventory_changes_are_rejected(self):
        folder, digest = write_batch(self.root, [ROW])
        with self.assertRaisesRegex(DemandArtifactError, "checksum"):
            load_comparison(folder)  # not the pinned publication
        (folder / "extra.txt").write_text("x", encoding="utf-8")
        with self.assertRaisesRegex(DemandArtifactError, "inventory"):
            load_comparison(folder, digest)

    def test_schema_duplicate_key_and_invalid_values_are_rejected(self):
        zoned = SCHEMA.set(1, pa.field("target_hour", pa.timestamp("us", tz="UTC")))
        cases = {
            "physical schema": ([ROW], zoned),
            "Duplicate key": ([ROW, ROW], SCHEMA),
            "invalid values": ([{**ROW, "weekly_prediction": None}], SCHEMA),
            "Invalid .* key": (
                [{**ROW, "target_hour": HOUR.replace(minute=1)}],
                SCHEMA,
            ),
        }
        for i, (message, (rows, schema)) in enumerate(cases.items()):
            with self.subTest(message=message):
                folder, digest = write_batch(self.root / str(i), rows, schema)
                with self.assertRaisesRegex(DemandArtifactError, message):
                    load_comparison(folder, digest)


class DemandRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            # Loaded once; serving continues after the files are removed.
            folder, digest = write_batch(tmp, [ROW])
            results = load_comparison(folder, digest)
        cls.server = uvicorn.Server(
            uvicorn.Config(demand_app.create_app(results), port=0, log_level="error")
        )
        cls.thread = threading.Thread(target=cls.server.run, daemon=True)
        cls.thread.start()
        deadline = time.monotonic() + 30
        while not cls.server.started:
            if time.monotonic() > deadline or not cls.thread.is_alive():
                raise RuntimeError("Fixture server did not start")
            time.sleep(0.05)
        port = cls.server.servers[0].sockets[0].getsockname()[1]
        cls.url = f"http://127.0.0.1:{port}/demand/forecast"

    @classmethod
    def tearDownClass(cls):
        cls.server.should_exit = True
        cls.thread.join(timeout=30)

    def get(self, query):
        try:
            with urlopen(f"{self.url}?{query}", timeout=10) as response:
                return response.status, json.load(response)
        except HTTPError as error:
            with error:
                return error.code, json.load(error)

    def test_weekly_default_separate_actual_and_full_precision(self):
        status, body = self.get("zone_id=7&target_hour=2024-01-25T19:00:00")
        self.assertEqual(status, 200)
        self.assertEqual(body["issue_hour"], "2024-01-25T19:00:00")
        self.assertEqual(body["target_hour"], "2024-01-25T19:00:00")
        self.assertEqual(
            (body["predicted_pickups"], body["forecast_method"]),
            (0, "weekly_baseline"),
        )
        self.assertEqual(body["actual_pickups"], 0)
        comparison = body["historical_comparison"]
        self.assertNotIn("actual", json.dumps(comparison))
        self.assertIn("simulated", comparison["label"])
        self.assertEqual(
            comparison["complete_history"]["model_prediction"], 1.0000000000000002
        )
        self.assertFalse(comparison["complete_history"]["simulated"])
        self.assertEqual(
            comparison["spread_delay"],
            {
                "simulated": True,
                "incomplete_history_flag": True,
                "previous_hour_pickups_seen": 3,
                "model_prediction": 2.5,
                "fallback_prediction": 0.0,
            },
        )
        self.assertEqual(comparison["concentrated_delay"]["fallback_prediction"], 1 / 3)

    def test_missing_results_return_404(self):
        for hour in ("2024-01-25T18:00:00", "2024-02-01T00:00:00"):
            with self.subTest(hour=hour):
                status, body = self.get(f"zone_id=7&target_hour={hour}")
                self.assertEqual(status, 404)
                self.assertIn(hour, body["detail"])

    def test_malformed_requests_return_422(self):
        good = "target_hour=2024-01-25T19:00:00"
        queries = [
            "zone_id=7",
            good,
            f"zone_id=abc&{good}",
            f"zone_id=7.5&{good}",
            f"zone_id=264&{good}",
            f"zone_id=0&{good}",
            "zone_id=7&target_hour=2024-01-25",
            "zone_id=7&target_hour=2024-01-25T19:30:00",
            "zone_id=7&target_hour=2024-01-25T19:00:00Z",
            "zone_id=7&target_hour=2024-01-25T19:00:00-05:00",
            "zone_id=7&target_hour=2024-01-32T19:00:00",
            "zone_id=7&target_hour=2024-01-25T24:00:00",
        ]
        for query in queries:
            with self.subTest(query=query):
                status, body = self.get(query)
                self.assertEqual(status, 422, body)
                self.assertEqual(body["detail"][0]["loc"][0], "query")


if __name__ == "__main__":
    unittest.main()
