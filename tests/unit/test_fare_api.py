"""Fare route validation and startup artifact checks."""

import json
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from taxi_intelligence.processing.zones import read_lookup
from taxi_intelligence.serving.fare_app import create_app


class FareApiTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.lookup_path = self.root / "taxi_zone_lookup.csv"
        self.lookup_path.write_text(
            "LocationID,Borough,Zone,service_zone\n"
            "1,Manhattan,Test Zone,Yellow Zone\n"
            "2,Brooklyn,Other Test Zone,Yellow Zone\n"
            "264,Unknown,Unknown,\n",
            encoding="utf-8",
        )
        self.contract_path = self.root / "zone-contract.json"
        self.contract_path.write_text(
            json.dumps(
                {
                    "geographic_boroughs": [
                        "Manhattan",
                        "Brooklyn",
                        "Queens",
                        "Bronx",
                        "Staten Island",
                    ],
                    "non_geographic_boroughs": ["Unknown"],
                    "non_geographic_zone_names": ["Unknown", "Outside of NYC"],
                }
            ),
            encoding="utf-8",
        )
        _, lookup_facts = read_lookup(
            self.lookup_path, json.loads(self.contract_path.read_text(encoding="utf-8"))
        )
        self.artifact_path = self.root / "route-medians.json"
        self.artifact_path.write_text(
            json.dumps(
                {
                    "artifact_version": 1,
                    "estimator": "route_median",
                    "target": "fare_amount",
                    "currency": "USD",
                    "median_method": "Spark percentile_approx (approximate)",
                    "median_accuracy": 1000,
                    "source": {
                        "batch_path": "processed/yellow/year=2024/month=01/v1/"
                        "batch=8e64286012e892812aeae741",
                        "batch_report_path": "report.json",
                        "accepted_parquet_path": "accepted",
                        "validation_run_id": "test-run",
                        "accepted_rows": 3,
                        "zone_lookup_path": "taxi_zone_lookup.csv",
                        "zone_lookup_sha256": lookup_facts["sha256"],
                    },
                    "training": {
                        "pickup_time_start_inclusive": "2024-01-01",
                        "pickup_time_end_exclusive": "2024-01-22",
                        "eligible_rows": 2,
                    },
                    "overall_training_median_usd": 12.8,
                    "route_count": 1,
                    "route_medians_usd": {"1": {"1": 105.0}},
                }
            ),
            encoding="utf-8",
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    def _client(self):
        app = create_app(
            self.artifact_path,
            self.lookup_path,
            self.contract_path,
        )
        return TestClient(app)

    def test_known_route_returns_route_median_and_requested_time_is_ignored(self):
        with self._client() as client:
            response = client.post(
                "/fare/estimate",
                json={
                    "pickup_zone_id": 1,
                    "dropoff_zone_id": 1,
                    "requested_pickup_datetime": "2024-01-22T12:30:00",
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "estimated_fare_usd": 105.0,
                "currency": "USD",
                "estimator": "route_median",
                "used_overall_median": False,
                "requested_time_affects_estimate": False,
            },
        )

    def test_unseen_route_uses_overall_training_median(self):
        with self._client() as client:
            response = client.post(
                "/fare/estimate",
                json={
                    "pickup_zone_id": 1,
                    "dropoff_zone_id": 2,
                    "requested_pickup_datetime": "2024-01-22T12:30:00",
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["estimated_fare_usd"], 12.8)
        self.assertTrue(response.json()["used_overall_median"])

    def test_non_geographic_or_unknown_zones_are_rejected(self):
        with self._client() as client:
            non_geographic = client.post(
                "/fare/estimate",
                json={
                    "pickup_zone_id": 1,
                    "dropoff_zone_id": 264,
                    "requested_pickup_datetime": "2024-01-22T12:30:00",
                },
            )
            unknown = client.post(
                "/fare/estimate",
                json={
                    "pickup_zone_id": 999,
                    "dropoff_zone_id": 1,
                    "requested_pickup_datetime": "2024-01-22T12:30:00",
                },
            )

        self.assertEqual(non_geographic.status_code, 422)
        self.assertEqual(unknown.status_code, 422)

    def test_missing_and_invalid_artifacts_fail_clearly(self):
        missing_path = self.root / "missing.json"
        with (
            self.assertRaisesRegex(FileNotFoundError, "Fare estimator artifact"),
            TestClient(create_app(missing_path, self.lookup_path, self.contract_path)),
        ):
            pass

        invalid_path = self.root / "invalid.json"
        invalid_path.write_text("{", encoding="utf-8")
        with (
            self.assertRaisesRegex(ValueError, "Invalid Fare estimator artifact JSON"),
            TestClient(create_app(invalid_path, self.lookup_path, self.contract_path)),
        ):
            pass


if __name__ == "__main__":
    unittest.main()
