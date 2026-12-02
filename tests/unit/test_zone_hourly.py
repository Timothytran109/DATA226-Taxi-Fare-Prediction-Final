"""January NTZ hour boundaries, coverage and readback checks."""

import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from pyspark.sql import functions as F

from taxi_intelligence.features.zone_hourly import (
    END,
    HOUR,
    START,
    accepted_pickups,
    aggregate_pickups,
    validate_readback,
    zone_hour_grid,
)
from taxi_intelligence.ingestion.inspect import create_spark_session


class ZoneHourlyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spark = create_spark_session("zone-hour-fixtures")
        cls.spark.sparkContext.setLogLevel("ERROR")
        cls.spark.conf.set("spark.sql.shuffle.partitions", "2")
        cls.spark.conf.set("spark.sql.session.timeZone", "America/Los_Angeles")

    @classmethod
    def tearDownClass(cls):
        cls.spark.stop()

    def test_hour_boundaries_ntz_zero_missing_and_reconciliation(self):
        zones = [1, 42]
        missing = START + 2 * HOUR
        rows = [
            (START, 1),
            (START, 1),
            (datetime(2024, 1, 1, 0, 59, 59, 999999), 1),
            (START + HOUR, 1),
            (datetime(2024, 1, 31, 23, 59, 59, 999999), 42),
        ]
        pickups = self.spark.createDataFrame(
            rows, "tpep_pickup_datetime timestamp_ntz, PULocationID int"
        )
        grid = zone_hour_grid(self.spark, zones, START, END, [missing])
        expected = aggregate_pickups(pickups, grid)
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "hourly")
            expected.write.parquet(path)
            saved = self.spark.read.parquet(path)
            by_key = {
                (r.zone_id, r.pickup_hour): (r.pickup_count, r.coverage_status)
                for r in saved.collect()
            }
            self.assertEqual(by_key[(1, START)], (3, "covered"))
            self.assertEqual(by_key[(1, START + HOUR)], (1, "covered"))
            self.assertEqual(by_key[(42, END - HOUR)], (1, "covered"))
            self.assertEqual(by_key[(42, START)], (0, "covered"))
            self.assertEqual(by_key[(1, missing)], (None, "missing"))
            self.assertEqual(by_key[(42, missing)], (None, "missing"))
            totals = validate_readback(saved, expected, len(rows), zones, START, END)
            self.assertEqual(totals["unique_keys"], 2 * 744)
            self.assertEqual(totals["pickup_count_sum"], 5)
            self.assertEqual(totals["zero_zone_hours"], 1483)
            self.assertEqual(totals["missing_zone_hours"], 2)

    def test_readback_rejects_duplicate_keys_invalid_missing_and_bad_totals(self):
        end = START + 2 * HOUR
        frame = self.spark.createDataFrame(
            [(1, START, 1, "covered"), (1, START + HOUR, None, "missing")],
            """zone_id int, pickup_hour timestamp_ntz, pickup_count bigint,
               coverage_status string""",
        )
        duplicate = frame.where("coverage_status = 'covered'")
        with self.assertRaisesRegex(ValueError, "grid keys"):
            validate_readback(duplicate.union(duplicate), frame, 1, [1], START, end)
        with self.assertRaisesRegex(ValueError, "coverage/count"):
            validate_readback(
                frame.fillna({"pickup_count": 0}), frame, 1, [1], START, end
            )
        with self.assertRaisesRegex(ValueError, "do not reconcile"):
            validate_readback(frame, frame, 2, [1], START, end)

    def test_accepted_preflight_rejects_count_geography_and_exclusive_end(self):
        trips = self.spark.createDataFrame(
            [(START, 1), (END, 1), (START, 264)],
            "tpep_pickup_datetime timestamp_ntz, PULocationID int",
        ).select(
            "*",
            F.array().cast("array<string>").alias("rejection_reasons"),
            F.lit("geographic").alias("pickup_zone_status"),
            F.lit("run").alias("validation_run_id"),
            F.lit("fixture:v1").alias("validation_contract"),
            F.lit("raw").alias("source_sha256"),
        )
        with tempfile.TemporaryDirectory() as tmp:
            for i, predicate in enumerate(
                [
                    "PULocationID = 1",
                    "tpep_pickup_datetime = TIMESTAMP_NTZ '2024-01-01'",
                ]
            ):
                with self.subTest(predicate=predicate):
                    folder = Path(tmp) / str(i)
                    trips.where(predicate).write.parquet(str(folder / "accepted"))
                    schema = self.spark.read.parquet(str(folder / "accepted")).schema
                    report = {
                        "output_schema": schema.jsonValue(),
                        "run_id": "run",
                        "contract": {"contract_id": "fixture"},
                        "identity": {"raw_sha256": "raw"},
                        "counts": {"accepted": 1},
                    }
                    with self.assertRaisesRegex(ValueError, "count differs"):
                        accepted_pickups(self.spark, folder, report, [1])
                    report["counts"]["accepted"] = 2
                    with self.assertRaisesRegex(ValueError, "eligibility"):
                        accepted_pickups(self.spark, folder, report, [1])


if __name__ == "__main__":
    unittest.main()
