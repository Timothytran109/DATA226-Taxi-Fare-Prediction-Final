"""Boundaries and reconciliation for read-only presentation summaries."""

import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from taxi_intelligence.ingestion.inspect import create_spark_session, inspect_file
from taxi_intelligence.ingestion.profile import chart_summaries


class ProfileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spark = create_spark_session("profile-fixture-test")
        cls.spark.sparkContext.setLogLevel("ERROR")

    @classmethod
    def tearDownClass(cls):
        cls.spark.stop()

    def test_chart_boundaries_and_shared_session(self):
        pickups = [
            datetime(2024, 1, 1),
            datetime(2024, 1, 1),
            datetime(2024, 1, 2),
            datetime(2023, 12, 31),
            None,
            datetime(2024, 1, 3),
            datetime(2024, 1, 31),
        ]
        distances = [0.0, 1.0, 21.0, -1.0, None, float("nan"), 20.0]
        frame = self.spark.createDataFrame(
            [(t, 1, 2, d, 10.0) for t, d in zip(pickups, distances, strict=True)],
            "tpep_pickup_datetime timestamp_ntz, PULocationID int, DOLocationID int, trip_distance double, fare_amount double",
        )
        summaries = chart_summaries(frame, "2024-01")
        self.assertEqual(sum(r["count"] for r in summaries["daily"]), 5)
        self.assertEqual(
            summaries["distance_categories"],
            {
                "plotted": 3,
                "above_limit": 1,
                "below_zero": 1,
                "null_or_nonfinite": 2,
            },
        )
        self.assertEqual(sum(summaries["histogram"]), 3)
        self.assertEqual(summaries["histogram"][-1], 1)  # inclusive 20-mile edge
        self.assertEqual(len(summaries["preview"]), 5)
        with tempfile.TemporaryDirectory() as folder:
            path = str(Path(folder) / "fixture.parquet")
            frame.write.parquet(path)
            result = inspect_file(path, "2024-01", spark=self.spark)
            self.assertEqual(result["observations"]["rows"], 7)
            self.assertEqual(result["observations"]["null_pickups"], 1)
            self.assertEqual(result["observations"]["out_of_month_pickups"], 1)
            self.assertEqual(
                self.spark.range(2).count(), 2
            )  # caller still owns session
        self.assertEqual(frame.count(), 7)


if __name__ == "__main__":
    unittest.main()
