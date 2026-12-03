import json
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

try:
    import pyarrow as pa
    import pyarrow.parquet as pq
    from fastapi.testclient import TestClient

    from taxi_intelligence.serving.fullspan_app import FullspanResults, create_app
except ImportError:  # API environment not installed
    TestClient = None

MODELS = ["weekly_baseline_pred", "previous_hour_pred", "linear_regression_pred", "gbt_pred"]


def _metrics(names):
    return {"rows": 10, **{name: {"mae": 1.0, "rmse": 2.0} for name in names}}


def _write_artifacts(root: Path) -> tuple[Path, Path]:
    artifacts = root / "artifacts"
    (artifacts / "fare").mkdir(parents=True)
    (artifacts / "demand" / "predictions").mkdir(parents=True)
    report = {
        "dataset": {"months": ["2023-01", "2024-02"], "month_count": 14, "raw_rows": 100, "accepted_rows": 90,
                    "quarantined_rows": 10, "uncompressed_bytes": 6_000_000_000, "files": ["ignored"]},
        "split": {"train": "2023", "validation": "Jan 2024", "test": "Feb 2024"},
        "fare": {"train_rows": 80, "validation": _metrics(["route_median_pred", "linear_regression_pred"]),
                 "test": _metrics(["route_median_pred", "linear_regression_pred"])},
        "demand": {"train_rows": 50, "zones": 2, "features": ["lag_1h"],
                   "validation": _metrics(MODELS), "test": _metrics(MODELS)},
    }
    (artifacts / "report.json").write_text(json.dumps(report))
    fare = {"overall_training_median_usd": 13.5, "route_medians_usd": {"1": {"2": 21.0}}}
    (artifacts / "fare" / "route-medians.json").write_text(json.dumps(fare))

    start = datetime(2024, 1, 31, 22)
    hours = [start + timedelta(hours=i) for i in range(4)]  # Jan 31 22:00 .. Feb 1 01:00
    rows = {"zone_id": [], "target_hour": [], "actual_pickups": [], **{m: [] for m in MODELS}}
    for zone in (1, 2):
        for i, hour in enumerate(hours):
            rows["zone_id"].append(zone)
            rows["target_hour"].append(hour)
            rows["actual_pickups"].append(float(10 * zone + i))
            for offset, model in enumerate(MODELS):
                rows[model].append(float(10 * zone + i + offset))
    table = pa.table({**rows, "target_hour": pa.array(rows["target_hour"], pa.timestamp("us"))})
    pq.write_table(table, artifacts / "demand" / "predictions" / "part-0.parquet")

    # Live model: prediction = 1 + 0.5 * lag_1h; every recorded hour has 10 pickups.
    live = {
        "model": "test", "trained_on": "2023",
        "intercept": 1.0,
        "numeric_weights": {"lag_1h": 0.5, "lag_24h": 0.0, "lag_168h": 0.0, "zone_hour_mean": 0.0},
        "hour_of_day_weights": [0.0] * 23, "day_of_week_weights": [0.0] * 6,
        "zone_hour_mean": {"1": [3.0] * 24, "2": [4.0] * 24},
        "history": {"first_hour": "2024-01-24T00:00:00", "hours": 194, "counts": {"1": [10] * 194, "2": [10] * 194}},
    }
    (artifacts / "demand" / "live-model.json").write_text(json.dumps(live))

    lookup = root / "taxi_zone_lookup.csv"
    lookup.write_text("LocationID,Borough,Zone,service_zone\n1,EWR,Newark Airport,EWR\n2,Queens,Jamaica Bay,Boro Zone\n")
    return artifacts, lookup


@unittest.skipIf(TestClient is None, "API environment (fastapi, pyarrow, httpx) not installed")
class FullspanApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        artifacts, lookup = _write_artifacts(Path(cls.tmp.name))
        cls.client = TestClient(create_app(FullspanResults(artifacts, lookup)))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_summary_drops_file_list_and_reports_range(self):
        body = self.client.get("/fullspan/summary").json()
        self.assertNotIn("files", body["dataset"])
        self.assertEqual(body["served_models"]["demand"], "linear_regression")
        self.assertEqual(body["prediction_range"]["first_hour"], "2024-01-31T22:00:00")

    def test_forecast_returns_actual_and_all_models(self):
        body = self.client.get("/fullspan/demand/forecast", params={"zone_id": 2, "target_hour": "2024-02-01T00:00:00"}).json()
        self.assertEqual(body["zone"], "Jamaica Bay")
        self.assertEqual(body["actual_pickups"], 22.0)
        self.assertEqual(body["served_prediction"], 24.0)
        self.assertEqual(body["split"], "test (February 2024)")

    def test_forecast_labels_january_as_validation(self):
        body = self.client.get("/fullspan/demand/forecast", params={"zone_id": 1, "target_hour": "2024-01-31T23:00:00"}).json()
        self.assertEqual(body["split"], "validation (January 2024)")

    def test_forecast_rejects_bad_hours(self):
        self.assertEqual(self.client.get("/fullspan/demand/forecast", params={"zone_id": 1, "target_hour": "2024-02-01T00:30:00"}).status_code, 422)
        self.assertEqual(self.client.get("/fullspan/demand/forecast", params={"zone_id": 1, "target_hour": "2023-06-01T00:00:00"}).status_code, 404)

    def test_day_is_sorted_with_per_model_error(self):
        body = self.client.get("/fullspan/demand/day", params={"zone_id": 1, "day": "2024-02-01"}).json()
        self.assertEqual([r["target_hour"][11:13] for r in body["hours"]], ["00", "01"])
        self.assertEqual(body["day_mae"]["weekly_baseline"], 0.0)
        self.assertEqual(body["day_mae"]["gbt"], 3.0)

    def test_fare_uses_route_median_then_overall_fallback(self):
        known = self.client.post("/fullspan/fare/estimate", json={"pickup_zone_id": 1, "dropoff_zone_id": 2}).json()
        self.assertEqual((known["estimated_fare_usd"], known["used_overall_median"]), (21.0, False))
        unseen = self.client.post("/fullspan/fare/estimate", json={"pickup_zone_id": 2, "dropoff_zone_id": 1}).json()
        self.assertEqual((unseen["estimated_fare_usd"], unseen["used_overall_median"]), (13.5, True))
        self.assertEqual(self.client.post("/fullspan/fare/estimate", json={"pickup_zone_id": 999, "dropoff_zone_id": 1}).status_code, 422)

    def test_live_prediction_uses_recorded_inputs_and_checks_spark(self):
        body = self.client.get("/fullspan/demand/live", params={"zone_id": 1, "target_hour": "2024-02-01T00:00:00"}).json()
        self.assertEqual(body["prediction"], 6.0)
        self.assertEqual(body["day_of_week"], "Thursday")
        self.assertEqual({v["source"] for k, v in body["inputs"].items() if k != "zone_hour_mean"}, {"recorded"})
        self.assertEqual(body["batch_check"], {"spark_batch_prediction": 14.0, "difference": -8.0, "actual_pickups": 12.0})

    def test_live_what_if_override_is_recomputed(self):
        body = self.client.get("/fullspan/demand/live", params={"zone_id": 1, "target_hour": "2024-02-01T00:00:00", "lag_1h": 20}).json()
        self.assertEqual(body["prediction"], 11.0)
        self.assertEqual(body["inputs"]["lag_1h"]["source"], "user")
        self.assertIsNone(body["batch_check"])

    def test_live_future_hour_needs_all_inputs(self):
        future = {"zone_id": 2, "target_hour": "2026-12-03T19:00:00"}
        self.assertEqual(self.client.get("/fullspan/demand/live", params=future).status_code, 422)
        body = self.client.get("/fullspan/demand/live", params={**future, "lag_1h": 8, "lag_24h": 1, "lag_168h": 1}).json()
        self.assertEqual(body["prediction"], 5.0)
        self.assertEqual(self.client.get("/fullspan/demand/profile", params={"zone_id": 2}).json()["typical_pickups_by_hour_2023"][0], 4.0)


if __name__ == "__main__":
    unittest.main()
