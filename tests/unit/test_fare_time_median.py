"""Time buckets, sparse and unseen fallbacks, selection and eligibility fixtures."""

import unittest
from datetime import datetime

from taxi_intelligence.ingestion.inspect import create_spark_session
from taxi_intelligence.models import fare_baseline
from taxi_intelligence.models.fare_time_median import (
    add_keys,
    apply_rules,
    attach,
    by_source,
    eligible_rows,
    evaluate,
    exclusions,
    fit_medians,
    same_rows,
    select_minimum,
)

TRIPS = """pickup_time timestamp_ntz, pickup_zone_id int, dropoff_zone_id int,
           fare_amount double"""


class FareTimeMedianTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spark = create_spark_session("fare-time-median-fixtures")
        cls.spark.sparkContext.setLogLevel("ERROR")
        cls.spark.conf.set("spark.sql.shuffle.partitions", "2")
        cls.spark.conf.set("spark.sql.session.timeZone", "America/Los_Angeles")

    @classmethod
    def tearDownClass(cls):
        cls.spark.stop()

    def test_day_type_and_time_of_day_boundaries(self):
        cases = [
            (datetime(2024, 2, 16, 0, 0), "weekday", "overnight"),  # Friday
            (datetime(2024, 2, 16, 5, 59, 59), "weekday", "overnight"),
            (datetime(2024, 2, 16, 6, 0), "weekday", "morning"),
            (datetime(2024, 2, 16, 9, 59), "weekday", "morning"),
            (datetime(2024, 2, 16, 10, 0), "weekday", "midday"),
            (datetime(2024, 2, 16, 16, 0), "weekday", "evening"),
            (datetime(2024, 2, 16, 20, 0), "weekday", "night"),
            (datetime(2024, 2, 16, 23, 59), "weekday", "night"),
            (datetime(2024, 2, 17, 0, 0), "weekend", "overnight"),  # Saturday
            (datetime(2024, 2, 18, 23, 59), "weekend", "night"),  # Sunday
            (datetime(2024, 2, 19, 12, 0), "weekday", "midday"),  # holiday Monday
            (datetime(2024, 3, 10, 2, 30), "weekend", "overnight"),
        ]
        frame = self.spark.createDataFrame([(c[0], 1, 1, 5.0) for c in cases], TRIPS)
        found = {
            r.pickup_time: (r.day_type, r.time_of_day)
            for r in add_keys(frame).collect()
        }
        for when, day_type, time_of_day in cases:
            self.assertEqual(found[when], (day_type, time_of_day), when)

    def test_sparse_and_unseen_fallbacks_rates_and_selection(self):
        noon, night = datetime(2024, 1, 3, 12), datetime(2024, 1, 3, 22)
        training = add_keys(
            self.spark.createDataFrame(
                [(noon, 1, 1, 10.0)] * 3
                + [(night, 1, 1, 30.0)]
                + [(noon, 2, 2, 8.0)] * 6,
                TRIPS,
            )
        )
        routes, buckets, overall = fit_medians(training)
        self.assertEqual(overall, 8.0)
        score_noon, score_night = datetime(2024, 2, 15, 12), datetime(2024, 2, 15, 22)
        trips = add_keys(
            self.spark.createDataFrame(
                [
                    (score_noon, 1, 1, 10.0),  # three-row bucket
                    (score_night, 1, 1, 30.0),  # one-row bucket
                    (datetime(2024, 2, 17, 12), 1, 1, 10.0),  # no weekend bucket
                    (score_noon, 9, 9, 20.0),  # unseen route
                    (score_noon, 9, 9, 20.0),  # repeated occurrence
                ],
                TRIPS,
            )
        )
        joined = attach(trips, routes, buckets, overall)
        result = evaluate(joined, [1, 2, 4])
        self.assertEqual(result["rows"], 5)
        self.assertEqual(result["plain_route_median"]["overall_fallback_rows"], 2)
        # Plain errors: 0, 20, 0, 12, 12.
        self.assertAlmostEqual(result["plain_route_median"]["mae_usd"], 44 / 5, 9)
        table = {r["minimum_bucket_rows"]: r for r in result["time_bucket_rule"]}
        for minimum, used, sparse, mae in (
            (1, 2, 1, 24 / 5),
            (2, 1, 2, 44 / 5),
            (4, 0, 3, 44 / 5),
        ):
            row = table[minimum]
            self.assertEqual(
                (row["bucket_median_rows"], row["route_fallback_rows"]), (used, sparse)
            )
            self.assertEqual(row["overall_fallback_rate"], 0.4)
            self.assertAlmostEqual(row["mae_usd"], mae, 9)
        self.assertEqual(
            select_minimum(result["time_bucket_rule"])["minimum_bucket_rows"], 1
        )
        tied = [r for r in result["time_bucket_rule"] if r["minimum_bucket_rows"] > 1]
        self.assertEqual(select_minimum(tied)["minimum_bucket_rows"], 4)
        sources = by_source(joined, 1)
        self.assertEqual(
            [sources[k]["rows"] for k in sources],
            [2, 1, 2],
        )
        self.assertEqual(sources["bucket_median"]["time_bucket_rule_mae_usd"], 0.0)
        self.assertEqual(sources["bucket_median"]["plain_route_median_mae_usd"], 10.0)

    def test_rules_match_the_existing_january_function(self):
        when = datetime(2024, 1, 5, 2, 30)
        accepted = self.spark.createDataFrame(
            [
                (when, 1, 1, 10.0),
                (when, 1, 1, 10.0),
                (when, 1, 2, 0.0),
                (when, 1, 2, float("nan")),
                (when, 1, 2, float("inf")),
                (when, 1, 2, None),
                (when, 1, 264, -1.0),
                (when, 1, None, 8.0),
            ],
            """tpep_pickup_datetime timestamp_ntz, PULocationID int,
               DOLocationID int, fare_amount double""",
        )
        flagged = apply_rules(accepted, [1, 2])
        reference, expected = fare_baseline.prepare_eligible_january_rows(
            accepted, [1, 2]
        )
        self.assertTrue(same_rows(eligible_rows(flagged), reference))
        counts = exclusions(flagged)
        for key in ("excluded_rows", "eligible_rows", "both_rules_rows"):
            self.assertEqual(counts[key], expected[key], key)
        self.assertEqual(counts["eligible_rows"], 2)


if __name__ == "__main__":
    unittest.main()
