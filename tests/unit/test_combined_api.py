"""The combined app serves both routes with the standalone response contracts."""

import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

try:
    from fastapi.testclient import TestClient
except ImportError as error:
    raise unittest.SkipTest(
        "FastAPI is not installed; see docs/handoffs/combined-api.md"
    ) from error

from taxi_intelligence.serving import app as combined
from taxi_intelligence.serving import demand_app, fare_app
from taxi_intelligence.serving.demand_results import PATH_ENV, DemandResults
from taxi_intelligence.serving.routes.fare import FareEstimator

HOUR = datetime(2024, 1, 25, 19)
# Invented fixture values, deliberately unlike the published artifacts.
ESTIMATOR = FareEstimator({(1, 1): 7.0}, 3.0, frozenset({1, 2}))
ROW = {
    "zone_id": 1,
    "target_hour": HOUR,
    "actual_pickup_count": 8,
    "weekly_prediction": 9,
    **{
        f"{name}_{suffix}": value
        for name in ("spread", "concentrated")
        for suffix, value in (
            ("flag", False),
            ("previous_count", 4),
            ("prediction", 1.5),
            ("fallback_prediction", 1.5),
        )
    },
    "complete_previous_count": 4,
    "complete_prediction": 1.5,
}
RESULTS = DemandResults({(1, HOUR): ROW}, frozenset({1}), "batch=fixture")


class CombinedApiTests(unittest.TestCase):
    def test_both_routes_respond_from_one_app(self):
        with TestClient(combined.create_app(ESTIMATOR, RESULTS)) as client:
            fare = client.post(
                "/fare/estimate",
                json={
                    "pickup_zone_id": 1,
                    "dropoff_zone_id": 2,
                    "requested_pickup_datetime": "2024-01-22T12:30:00",
                },
            )
            demand = client.get(
                "/demand/forecast",
                params={"zone_id": 1, "target_hour": HOUR.isoformat()},
            )
        self.assertEqual((fare.status_code, demand.status_code), (200, 200))
        self.assertEqual(fare.json()["estimated_fare_usd"], 3.0)
        self.assertTrue(fare.json()["used_overall_median"])
        self.assertEqual(
            (demand.json()["predicted_pickups"], demand.json()["actual_pickups"]),
            (9, 8),
        )

    def test_openapi_contracts_match_the_standalone_apps(self):
        schema = combined.create_app(ESTIMATOR, RESULTS).openapi()
        self.assertEqual(
            sorted(schema["paths"]), ["/demand/forecast", "/fare/estimate"]
        )
        for standalone in (
            fare_app.create_app().openapi(),
            demand_app.create_app(RESULTS).openapi(),
        ):
            for path, operations in standalone["paths"].items():
                self.assertEqual(schema["paths"][path], operations)
            for name, model in standalone["components"]["schemas"].items():
                self.assertEqual(schema["components"]["schemas"][name], model)

    def assert_startup_fails(self, environment_name, message):
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.dict(os.environ, {environment_name: str(Path(tmp) / "no")}),
            mock.patch.object(combined.uvicorn, "run") as run,
            self.assertLogs(level="ERROR") as logs,
        ):
            self.assertEqual(combined.main([]), 1)
        self.assertIn(message, logs.output[0])
        run.assert_not_called()

    def test_invalid_fare_artifact_stops_startup(self):
        self.assert_startup_fails("TAXI_FARE_ARTIFACT_PATH", "Fare estimator artifact")

    def test_invalid_demand_artifact_stops_startup(self):
        with mock.patch.object(
            combined.fare, "load_fare_estimator", return_value=ESTIMATOR
        ):
            self.assert_startup_fails(PATH_ENV, "Demand comparison artifact")


if __name__ == "__main__":
    unittest.main()
