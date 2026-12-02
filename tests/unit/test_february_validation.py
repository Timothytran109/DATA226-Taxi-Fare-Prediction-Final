"""Second-month configuration and leap-day validation fixtures."""

import json
import tempfile
import unittest
from datetime import datetime

from taxi_intelligence.ingestion.inspect import create_spark_session
from taxi_intelligence.processing.batch import MONTH_CONFIGS, inputs
from taxi_intelligence.processing.validation import (
    annotate_trips,
    check_preservation,
    split_trips,
    validation_month,
)


class FebruaryValidationTests(unittest.TestCase):
    def test_contract_changes_only_id_and_bounds_and_rejects_a_mismatched_month(self):
        jan_path, jan_manifest = MONTH_CONFIGS["2024-01"]
        feb_path, _ = MONTH_CONFIGS["2024-02"]
        jan = json.loads(jan_path.read_text(encoding="utf-8"))
        feb = json.loads(feb_path.read_text(encoding="utf-8"))
        self.assertEqual(
            {key for key in feb if feb[key] != jan[key]},
            {"contract_id", "pickup_start", "pickup_end"},
        )
        self.assertEqual(set(feb), set(jan))
        self.assertEqual(validation_month(feb), "2024-02")
        with self.assertRaisesRegex(ValueError, "pickup window"):
            validation_month({**feb, "pickup_end": "2024-02-29"})
        with (
            tempfile.TemporaryDirectory() as root,
            self.assertRaisesRegex(ValueError, "manifest month does not match"),
        ):
            inputs(root, feb_path, jan_manifest)

    def test_leap_day_half_open_ntz_window_and_preservation(self):
        feb_path, _ = MONTH_CONFIGS["2024-02"]
        contract = json.loads(feb_path.read_text(encoding="utf-8"))
        jan_end = datetime(2024, 1, 31, 23, 59, 59, 999999)
        feb_start = datetime(2024, 2, 1)
        leap_start = datetime(2024, 2, 29)
        leap_end = datetime(2024, 2, 29, 23, 59, 59, 999999)
        march_start = datetime(2024, 3, 1)
        rows = [
            (jan_end, None, 1, 35.0, None),
            (feb_start, None, 1, 0.0, None),
            (feb_start, None, 1, 0.0, None),
            (leap_start, feb_start, 42, None, None),
            (leap_end, march_start, 42, 21.0, None),
            (march_start, None, 1, 0.0, None),
            (march_start, None, 264, 1.0, None),
            (leap_start, None, 265, 1.0, None),
            (None, None, 42, 1.0, None),
            (leap_start, None, 999, 1.0, None),
            (leap_start, None, None, 1.0, None),
        ]
        spark = create_spark_session("february-validation-fixtures")
        try:
            spark.sparkContext.setLogLevel("ERROR")
            spark.conf.set("spark.sql.session.timeZone", "America/Los_Angeles")
            spark.conf.set("spark.sql.shuffle.partitions", "2")
            raw = spark.createDataFrame(
                rows,
                "tpep_pickup_datetime timestamp_ntz, tpep_dropoff_datetime timestamp_ntz, "
                "PULocationID int, trip_distance double, passenger_count long",
            )
            lookup = spark.createDataFrame(
                [(1, True), (42, True), (264, False), (265, False)],
                "LocationID int, geographic boolean",
            )
            accepted, quarantine = split_trips(
                annotate_trips(raw, lookup, contract, "fixture-sha", "fixture-run")
            )
            self.assertEqual(
                check_preservation(
                    raw,
                    accepted,
                    quarantine,
                    lookup,
                    contract,
                    "fixture-sha",
                    "fixture-run",
                ),
                {"input": 11, "accepted": 4, "quarantined": 7},
            )
            by_time = accepted.orderBy("tpep_pickup_datetime").collect()
            self.assertEqual(
                [r.tpep_pickup_datetime for r in by_time],
                [feb_start, feb_start, leap_start, leap_end],
            )
            self.assertTrue(all(row.passenger_count is None for row in by_time))
            self.assertTrue(
                all(
                    row.validation_contract == "yellow-february-trip-validation:v1"
                    for row in by_time
                )
            )
            self.assertEqual(
                by_time[0].quality_flags, ["DISTANCE_ZERO", "DROPOFF_MISSING"]
            )
            self.assertEqual(
                by_time[2].quality_flags, ["DISTANCE_MISSING", "DROPOFF_BEFORE_PICKUP"]
            )
            self.assertEqual(by_time[3].trip_distance, 21.0)
            self.assertCountEqual(
                [r.rejection_reasons for r in quarantine.collect()],
                [
                    ["PICKUP_OUTSIDE_MONTH"],
                    ["PICKUP_OUTSIDE_MONTH"],
                    ["PICKUP_OUTSIDE_MONTH", "PICKUP_ZONE_NON_GEOGRAPHIC"],
                    ["PICKUP_ZONE_NON_GEOGRAPHIC"],
                    ["PICKUP_TIMESTAMP_MISSING"],
                    ["PICKUP_ZONE_UNMAPPED"],
                    ["PICKUP_ZONE_MISSING"],
                ],
            )
        finally:
            spark.stop()


if __name__ == "__main__":
    unittest.main()
