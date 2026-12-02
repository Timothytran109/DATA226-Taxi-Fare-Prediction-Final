"""Training-only fare features and paired baseline/model scoring."""

import unittest
from datetime import datetime

from taxi_intelligence.ingestion.inspect import create_spark_session
from taxi_intelligence.models.fare_model import evaluate_january_fare_model


class FareModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spark = create_spark_session("fare-model-fixtures")
        cls.spark.sparkContext.setLogLevel("ERROR")
        cls.spark.conf.set("spark.sql.shuffle.partitions", "2")

    @classmethod
    def tearDownClass(cls):
        cls.spark.stop()

    def test_training_only_categories_unseen_zones_and_duplicate_scoring(self):
        rows = [
            (datetime(2024, 1, 1), 1, 2, 10.0),
            (datetime(2024, 1, 2), 1, 2, 12.0),
            (datetime(2024, 1, 3), 2, 1, 20.0),
            (datetime(2024, 1, 4), 2, 1, 24.0),
            (datetime(2024, 1, 22), 3, 1, 18.0),
            (datetime(2024, 1, 23), 1, 3, 19.0),
            (datetime(2024, 1, 25), 3, 3, 20.0),
            (datetime(2024, 1, 25), 3, 3, 20.0),
            (datetime(2024, 1, 27), 2, 1, 25.0),
            (datetime(2024, 1, 28), 1, 264, 20.0),
            (datetime(2024, 1, 28), 1, 2, 0.0),
            (datetime(2024, 1, 28), 1, 264, 0.0),
        ]
        accepted = self.spark.createDataFrame(
            rows,
            """tpep_pickup_datetime timestamp_ntz, PULocationID int,
               DOLocationID int, fare_amount double""",
        )

        result, model = evaluate_january_fare_model(
            accepted,
            geographic_zone_ids=[1, 2, 3],
            expected_input_rows=len(rows),
        )

        self.assertEqual(result["eligibility"]["excluded_rows"], 3)
        self.assertEqual(result["eligibility"]["both_rules_rows"], 1)
        self.assertEqual(
            result["split_rows"],
            {"train": 4, "validation": 2, "test": 3},
        )
        self.assertEqual(
            result["preprocessing"]["training_zone_category_counts"],
            {"pickup_zone": 2, "dropoff_zone": 2},
        )
        self.assertNotIn("3", model.stages[0].labels)
        self.assertNotIn("3", model.stages[1].labels)
        self.assertEqual(
            result["validation"]["baseline_scored_rows"],
            result["validation"]["model_scored_rows"],
        )
        self.assertTrue(result["validation"]["same_trip_occurrences_verified"])
        self.assertEqual(result["test"]["baseline_scored_rows"], 3)
        self.assertEqual(result["test"]["model_scored_rows"], 3)
        self.assertTrue(result["test"]["same_trip_occurrences_verified"])
        self.assertEqual(result["test"]["baseline_fallback_rows"], 2)
        self.assertIn(
            result["validation"]["recommendation"],
            {"route_median", "spark_linear_regression"},
        )


if __name__ == "__main__":
    unittest.main()
