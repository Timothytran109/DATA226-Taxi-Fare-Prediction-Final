"""Weekly lag join, missing history, split boundaries and MAE fixtures."""

import unittest
from datetime import datetime, timedelta

from taxi_intelligence.ingestion.inspect import create_spark_session
from taxi_intelligence.models.demand.baseline import (
    eligible_predictions,
    join_weekly_lag,
    summarize,
    with_split,
)

START = datetime(2024, 1, 1)
HOUR, WEEK = timedelta(hours=1), timedelta(days=7)
SCHEMA = """zone_id int, pickup_hour timestamp_ntz, pickup_count bigint,
            coverage_status string"""


class DemandBaselineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spark = create_spark_session("demand-baseline-fixtures")
        cls.spark.sparkContext.setLogLevel("ERROR")
        cls.spark.conf.set("spark.sql.shuffle.partitions", "2")
        # A DST-observing session zone must not shift NTZ clock values.
        cls.spark.conf.set("spark.sql.session.timeZone", "America/Los_Angeles")

    @classmethod
    def tearDownClass(cls):
        cls.spark.stop()

    def frame(self, rows):
        return self.spark.createDataFrame(rows, SCHEMA)

    def test_exact_zone_and_offset_zero_and_missing_history(self):
        target = datetime(2024, 1, 22)
        lag = target - WEEK
        history = self.frame(
            [
                (1, lag, 0, "covered"),
                (1, lag + HOUR, 99, "covered"),
                (2, lag, None, "missing"),
                (3, lag, None, "covered"),
                (4, lag + HOUR, 50, "covered"),
                (5, lag, 7, "missing"),
                (7, lag, 8, "covered"),
            ]
        )
        targets = self.frame(
            [(zone, target, 4, "covered") for zone in range(1, 7)]
            + [(7, target, None, "missing"), (1, START, 4, "covered")]
        )
        joined = join_weekly_lag(targets, history, START)
        rows = {(r.zone_id, r.target_hour): r for r in joined.collect()}
        self.assertEqual(len(rows), 8)
        found = {
            key: (r.predicted_pickup_count, r.exclusion_reason)
            for key, r in rows.items()
        }
        self.assertEqual(found[1, target], (0, None))
        self.assertEqual(found[2, target], (None, "lag_uncovered"))
        self.assertEqual(found[3, target], (None, "lag_unavailable"))
        self.assertEqual(found[4, target], (None, "lag_absent"))
        self.assertEqual(found[5, target], (None, "lag_uncovered"))
        self.assertEqual(found[6, target], (None, "lag_absent"))
        self.assertEqual(found[7, target], (8, "target_unavailable"))
        self.assertEqual(found[1, START], (None, "lag_before_input"))
        self.assertEqual(rows[1, target].lag_hour, lag)

    def test_offset_preserves_ntz_clock_across_a_dst_change(self):
        target = datetime(2024, 3, 17, 2, 0)
        rows = [(1, target - WEEK, 5, "covered"), (1, target, 6, "covered")]
        joined = join_weekly_lag(self.frame(rows[1:]), self.frame(rows), START)
        (row,) = joined.collect()
        self.assertEqual(row.lag_hour, datetime(2024, 3, 10, 2, 0))
        self.assertEqual(row.target_hour, target)
        self.assertEqual(row.predicted_pickup_count, 5)

    def test_duplicate_keys_are_rejected(self):
        one = self.frame([(1, START, 1, "covered")])
        with self.assertRaisesRegex(ValueError, "history"):
            join_weekly_lag(one, one.union(one), START)
        with self.assertRaisesRegex(ValueError, "targets"):
            join_weekly_lag(one.union(one), one, START)

    def test_split_boundaries_mae_and_eligible_keys(self):
        hours = [
            START,
            datetime(2024, 1, 14, 23),
            datetime(2024, 1, 15),
            datetime(2024, 1, 21, 23),
            datetime(2024, 1, 22),
            datetime(2024, 1, 24, 23),
            datetime(2024, 1, 25),
            datetime(2024, 1, 31, 23),
        ]
        counts = dict(zip(hours, [1, 2, 4, 10, 4, 14, 5, 20], strict=True))
        # Lag-only rows: present as history, left out of the targets.
        counts.update({datetime(2024, 1, 17, 23): 11, datetime(2024, 1, 18): 6})
        everything = self.frame([(1, h, c, "covered") for h, c in counts.items()])
        targets = self.frame([(1, h, counts[h], "covered") for h in hours])
        scored = with_split(join_weekly_lag(targets, everything, START))
        result = summarize(scored)
        self.assertEqual(result["train"]["target_rows"], 4)
        self.assertEqual(result["validation"]["target_rows"], 2)
        self.assertEqual(result["test"]["target_rows"], 2)
        # Jan 22 uses Jan 15 (4 vs 4); Jan 24 23:00 uses Jan 17 23:00 (11 vs 14).
        self.assertEqual(result["validation"]["scored_rows"], 2)
        self.assertEqual(result["validation"]["mae_pickups_per_zone_hour"], 1.5)
        # Jan 25 uses Jan 18 (6 vs 5); Jan 31 23:00 uses Jan 24 23:00 (14 vs 20).
        self.assertEqual(result["test"]["mae_pickups_per_zone_hour"], 3.5)
        keys = {r.target_hour for r in eligible_predictions(scored).collect()}
        self.assertNotIn(START, keys)
        self.assertEqual(
            len(keys), sum(split["scored_rows"] for split in result.values())
        )

    def test_unscored_split_reports_no_mae_and_outside_hours_fail(self):
        one = self.frame([(1, START, 1, "covered")])
        result = summarize(with_split(join_weekly_lag(one, one, START)))
        self.assertEqual(result["train"]["excluded_by_reason"]["lag_before_input"], 1)
        self.assertIsNone(result["train"]["mae_pickups_per_zone_hour"])
        self.assertEqual(result["test"]["target_rows"], 0)
        late = self.frame([(1, datetime(2024, 2, 1), 1, "covered")])
        with self.assertRaisesRegex(ValueError, "outside"):
            with_split(join_weekly_lag(late, late, START))


if __name__ == "__main__":
    unittest.main()
