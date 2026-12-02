"""Eligibility, chronological splits, route medians and unseen-route fallback."""

import unittest
from datetime import datetime

from taxi_intelligence.ingestion.inspect import create_spark_session
from taxi_intelligence.models.fare_baseline import evaluate_january_fare_baseline


class FareBaselineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spark = create_spark_session("fare-baseline-fixtures")
        cls.spark.sparkContext.setLogLevel("ERROR")
        cls.spark.conf.set("spark.sql.shuffle.partitions", "2")

    @classmethod
    def tearDownClass(cls):
        cls.spark.stop()

    def test_january_eligibility_training_only_medians_and_fallback(self):
        rows = [
            (datetime(2024, 1, 1), 1, 2, 10.0),
            (datetime(2024, 1, 2), 1, 2, 15.0),
            (datetime(2024, 1, 3), 1, 2, 20.0),
            (datetime(2024, 1, 4), 2, 1, 40.0),
            (datetime(2024, 1, 5), 2, 1, 50.0),
            (datetime(2024, 1, 22), 1, 2, 18.0),
            (datetime(2024, 1, 23), 1, 1, 100.0),
            (datetime(2024, 1, 25), 2, 2, 30.0),
            (datetime(2024, 1, 26), 1, 2, 19.0),
            (datetime(2024, 1, 10), 1, 264, 25.0),
            (datetime(2024, 1, 10), 1, None, 25.0),
            (datetime(2024, 1, 10), 1, 1, 0.0),
            (datetime(2024, 1, 10), 1, 1, -2.0),
            (datetime(2024, 1, 10), 1, 1, float("nan")),
            (datetime(2024, 1, 10), 1, 1, float("inf")),
            (datetime(2024, 1, 10), 1, 1, float("-inf")),
            (datetime(2024, 1, 10), 1, 1, None),
            (datetime(2024, 1, 10), 1, 264, 0.0),
        ]
        accepted = self.spark.createDataFrame(
            rows,
            """tpep_pickup_datetime timestamp_ntz, PULocationID int,
               DOLocationID int, fare_amount double""",
        )

        result = evaluate_january_fare_baseline(
            accepted,
            geographic_zone_ids=[1, 2],
            expected_input_rows=len(rows),
        )

        self.assertEqual(
            result["eligibility"],
            {
                "input_rows": 18,
                "dropoff_not_geographic_rows": 3,
                "fare_not_finite_positive_rows": 7,
                "both_rules_rows": 1,
                "pickup_outside_january_rows": 0,
                "excluded_rows": 9,
                "eligible_rows": 9,
            },
        )
        self.assertEqual(
            result["split_rows"],
            {"train": 5, "validation": 2, "test": 2},
        )
        self.assertEqual(result["medians"]["training_rows"], 5)
        self.assertEqual(result["medians"]["overall_training_median_usd"], 20.0)
        self.assertEqual(
            result["medians"]["method"], "Spark percentile_approx (approximate)"
        )
        self.assertEqual(
            result["evaluation"]["validation"],
            {
                "input_rows": 2,
                "scored_rows": 2,
                "row_count_preserved": True,
                "mae_usd": 41.5,
                "fallback_rows": 1,
                "fallback_rate": 0.5,
            },
        )
        self.assertEqual(
            result["evaluation"]["test"],
            {
                "input_rows": 2,
                "scored_rows": 2,
                "row_count_preserved": True,
                "mae_usd": 7.0,
                "fallback_rows": 1,
                "fallback_rate": 0.5,
            },
        )


if __name__ == "__main__":
    unittest.main()
