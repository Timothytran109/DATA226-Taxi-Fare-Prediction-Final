"""Eligibility, source occurrence preservation and conservative output reuse."""

import csv
import json
import shutil
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from taxi_intelligence.ingestion.acquire import file_facts
from taxi_intelligence.ingestion.inspect import create_spark_session
from taxi_intelligence.processing.batch import process
from taxi_intelligence.processing.validation import (
    annotate_trips,
    bounded_metrics,
    check_preservation,
    split_trips,
)
from taxi_intelligence.processing.zones import read_lookup

CONTRACT_PATH = Path("/app/configs/contracts/yellow-january-v1.json")


class TripValidationTests(unittest.TestCase):
    def setUp(self):
        self.spark = create_spark_session("trip-validation-fixtures")
        self.spark.sparkContext.setLogLevel("ERROR")
        self.spark.conf.set("spark.sql.shuffle.partitions", "2")
        self.contract = json.loads(CONTRACT_PATH.read_text())
        self.lookup = self.spark.createDataFrame(
            [(1, True), (42, True), (264, False), (265, False)],
            "LocationID int, geographic boolean",
        )
        self.rows = [
            (datetime(2024, 1, 1), None, 1, 0.0, None),
            (datetime(2024, 1, 1), None, 1, 0.0, None),  # identical occurrence retained
            (datetime(2024, 1, 31, 23, 59), datetime(2024, 1, 1), 42, 35.0, None),
            (datetime(2024, 2, 1), None, 42, 1.0, None),
            (datetime(2023, 12, 31, 23, 59), None, 42, 2.0, None),
            (None, None, 42, None, None),
            (datetime(2024, 1, 10), None, None, float("nan"), None),
            (datetime(2024, 1, 10), None, 264, -1.0, None),
            (datetime(2024, 1, 10), None, 265, 10000.0, None),
            (datetime(2024, 1, 10), None, 999, 1.0, None),
            (datetime(2024, 2, 1), None, 264, 2.0, None),
            (None, None, None, float("inf"), None),
        ]
        self.raw = self.spark.createDataFrame(
            self.rows,
            "tpep_pickup_datetime timestamp_ntz, tpep_dropoff_datetime timestamp_ntz, PULocationID int, trip_distance double, passenger_count long",
        )

    def tearDown(self):
        self.spark.stop()

    def test_boundaries_overlap_flags_nulls_and_identical_rows(self):
        annotated = annotate_trips(
            self.raw, self.lookup, self.contract, "fixture-sha", "fixture-run"
        )
        accepted, quarantine = split_trips(annotated)
        counts = check_preservation(
            self.raw,
            accepted,
            quarantine,
            self.lookup,
            self.contract,
            "fixture-sha",
            "fixture-run",
        )
        self.assertEqual(counts, {"input": 12, "accepted": 3, "quarantined": 9})
        self.assertEqual(accepted.where("trip_distance = 0").count(), 2)
        self.assertEqual(accepted.where("trip_distance > 20").count(), 1)
        self.assertEqual(accepted.where("passenger_count IS NULL").count(), 3)
        reasons = [r.rejection_reasons for r in quarantine.collect()]
        self.assertIn(["PICKUP_OUTSIDE_MONTH", "PICKUP_ZONE_NON_GEOGRAPHIC"], reasons)
        self.assertIn(["PICKUP_TIMESTAMP_MISSING", "PICKUP_ZONE_MISSING"], reasons)
        self.assertIn(["PICKUP_ZONE_UNMAPPED"], reasons)
        self.assertTrue(all(reasons))
        flags = [set(r.quality_flags) for r in accepted.collect()]
        self.assertIn({"DISTANCE_ZERO", "DROPOFF_MISSING"}, flags)
        self.assertIn({"DROPOFF_BEFORE_PICKUP"}, flags)
        metrics = bounded_metrics(annotated, self.contract)
        self.assertEqual(
            metrics["non_geographic_location_counts"], {"264": 2, "265": 1}
        )
        self.assertEqual(metrics["zone_statuses"]["unmapped"], 1)

    def test_lookup_must_not_multiply_and_optional_fields_not_required(self):
        duplicate = self.spark.createDataFrame(
            [(42, True), (42, False)], "LocationID int, geographic boolean"
        )
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            annotate_trips(self.raw, duplicate, self.contract, "sha", "run")
        minimal = self.raw.select("tpep_pickup_datetime", "PULocationID")
        a, q = split_trips(
            annotate_trips(minimal, self.lookup, self.contract, "sha", "run")
        )
        self.assertEqual(a.count() + q.count(), 12)

    def test_batch_publication_reuse_and_incomplete_collision(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            data = root / "data"
            source = data / "raw/yellow/year=2024/month=01/fixture.parquet"
            source.parent.mkdir(parents=True)
            spark_out = root / "fixture-parts"
            self.raw.coalesce(1).write.parquet(str(spark_out))
            shutil.copyfile(next(spark_out.glob("*.parquet")), source)
            manifest = {
                "manifest_version": 1,
                "dataset": "fixture",
                "intended_month": "2024-01",
                "url": "https://example.test/fixture.parquet",
                "official_source_page": "https://example.test/",
                "destination": "data/raw/yellow/year=2024/month=01/fixture.parquet",
            }
            manifest_path = root / "source.json"
            manifest_path.write_text(json.dumps(manifest))
            source.with_name(source.name + ".receipt.json").write_text(
                json.dumps({"source": manifest, "facts": file_facts(source)})
            )
            zone_manifest = json.loads(
                Path("/app/configs/source-manifests/taxi-zones.json").read_text()
            )
            (root / "taxi-zones.json").write_text(json.dumps(zone_manifest))
            zones = data / "reference/taxi_zones/taxi_zone_lookup.csv"
            zones.parent.mkdir(parents=True)
            with zones.open("w", newline="") as out:
                writer = csv.writer(out)
                writer.writerow(["LocationID", "Borough", "Zone", "service_zone"])
                writer.writerows(
                    [
                        (1, "EWR", "Newark Airport", "EWR"),
                        (42, "Manhattan", "Test zone", "Yellow Zone"),
                        (264, "Unknown", "N/A", "N/A"),
                        (265, "N/A", "Outside of NYC", "N/A"),
                    ]
                )
            _, facts = read_lookup(zones, self.contract)
            zones.with_name(zones.name + ".receipt.json").write_text(
                json.dumps({"source": zone_manifest, "facts": facts})
            )
            self.spark.stop()
            first = process(data, CONTRACT_PATH, manifest_path)
            self.assertEqual(first["status"], "published")
            report_path = Path(first["report_path"])
            original = report_path.read_bytes()
            second = process(data, CONTRACT_PATH, manifest_path)
            self.assertEqual(second["status"], "reused")
            self.assertEqual(original, report_path.read_bytes())
            report_path.unlink()  # fixture only: simulate interrupted publication marker
            with self.assertRaisesRegex(ValueError, "Incomplete"):
                process(data, CONTRACT_PATH, manifest_path)


if __name__ == "__main__":
    unittest.main()
