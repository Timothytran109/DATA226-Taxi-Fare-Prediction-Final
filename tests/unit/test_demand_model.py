"""Demand model features, parity, leakage exclusions and paired comparison."""

import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

try:
    import numpy  # noqa: F401
except ImportError as error:
    raise unittest.SkipTest(
        "Spark MLlib needs NumPy; see docs/handoffs/demand-model.md"
    ) from error

from pyspark.ml import PipelineModel
from pyspark.sql import functions as F

from taxi_intelligence.ingestion.inspect import create_spark_session
from taxi_intelligence.models.demand.model import (
    HISTORY_COLUMNS,
    INPUT_COLUMNS,
    compare,
    fit_pipeline,
    history_ready,
    offline_features,
    predict,
    predict_scenarios,
    replay_example,
    summarize,
)

START = datetime(2024, 1, 1)
HOUR = timedelta(hours=1)
HOURLY = """zone_id int, pickup_hour timestamp_ntz, pickup_count bigint,
            coverage_status string"""
KEYS = ["zone_id", "target_hour"]


class DemandModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spark = create_spark_session("demand-model-fixtures")
        cls.spark.sparkContext.setLogLevel("ERROR")
        cls.spark.conf.set("spark.sql.shuffle.partitions", "2")
        # A DST-observing session zone must not shift NTZ clock or calendar fields.
        cls.spark.conf.set("spark.sql.session.timeZone", "America/Los_Angeles")
        rows = [
            (zone, START + i * HOUR, (zone * 7 + i * 3) % 11, "covered")
            for zone in (1, 2)
            for i in range(24 * 16)
        ]
        cls.hourly = cls.spark.createDataFrame(rows, HOURLY)
        cls.counts = {(z, h): c for z, h, c, _ in rows}
        cls.features = offline_features(cls.hourly).cache()
        cls.model = fit_pipeline(cls.features.where(history_ready()))

    @classmethod
    def tearDownClass(cls):
        cls.spark.stop()

    def test_offline_lags_zero_and_unavailable_history(self):
        rows = {(r.zone_id, r.target_hour): r for r in self.features.collect()}
        self.assertEqual(len(rows), len(self.counts))
        target = START + 200 * HOUR
        row = rows[1, target]
        self.assertEqual(
            row.observed_previous_hour_pickup_count, self.counts[1, target - HOUR]
        )
        self.assertEqual(
            row.restored_two_hours_ago_pickup_count, self.counts[1, target - 2 * HOUR]
        )
        self.assertEqual(
            row.weekly_lag_pickup_count, self.counts[1, target - 168 * HOUR]
        )
        warmup = rows[1, START + 167 * HOUR]
        self.assertIsNone(warmup.weekly_lag_pickup_count)
        self.assertEqual(warmup.weekly_lag_coverage_status, "missing")
        self.assertEqual(
            self.features.where(history_ready()).count(), 2 * (24 * 16 - 168)
        )

    def test_pipeline_zero_null_uncovered_calendar_and_reload(self):
        target = datetime(2024, 3, 10, 2)  # Skipped wall-clock hour in the session.
        base = [target, 0, "covered", 0, "covered", 0, "covered"]
        schema = self.features.select("zone_id", *INPUT_COLUMNS).schema
        null_count = list(base)
        null_count[1] = None
        uncovered = list(base)
        uncovered[4] = "missing"
        frame = self.spark.createDataFrame(
            [(1, *base), (2, *null_count), (3, *uncovered)], schema
        )
        found = {
            r.zone_id: r.model_prediction
            for r in predict(self.model, frame, KEYS).collect()
        }
        self.assertIsNotNone(found[1])
        self.assertGreaterEqual(found[1], 0)
        self.assertIsNone(found[2])
        self.assertIsNone(found[3])
        engineered = self.model.stages[0].transform(frame.where("zone_id = 1")).first()
        self.assertEqual((engineered.hour_of_day, engineered.day_of_week), (2, 6))
        self.assertEqual(engineered.previous_hour_count, 0.0)
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "pipeline")
            self.model.write().save(path)
            reloaded = PipelineModel.load(path)
            self.assertEqual(
                {
                    r.zone_id: r.model_prediction
                    for r in predict(reloaded, frame, KEYS).collect()
                },
                found,
            )
        assembled = self.model.stages[2].getInputCols()
        self.assertEqual(
            assembled,
            [
                "hour_vector",
                "day_vector",
                "previous_hour_count",
                "two_hours_ago_count",
                "weekly_lag_count",
            ],
        )

    def test_paired_comparison_flags_fallback_and_affected_union(self):
        hour = START + 200 * HOUR
        complete = self.features.where(
            F.col("target_hour") == F.lit(hour.isoformat()).cast("timestamp_ntz")
        ).select("zone_id", "issue_hour", "target_hour", *HISTORY_COLUMNS)
        slices = []
        # Zone 1 is delayed only under spread; zone 2 only under concentrated.
        for name, delayed_zone in [
            ("complete", None),
            ("spread", 1),
            ("concentrated", 2),
        ]:
            delayed = F.coalesce(F.col("zone_id") == F.lit(delayed_zone), F.lit(False))
            slices.append(
                complete.withColumn(
                    "observed_previous_hour_pickup_count",
                    F.when(delayed, F.lit(0).cast("bigint")).otherwise(
                        F.col("observed_previous_hour_pickup_count")
                    ),
                )
                .withColumn("simulated_incomplete_history", delayed)
                .withColumn("scenario", F.lit(name))
            )
        scoring = slices[0].unionByName(slices[1]).unionByName(slices[2])
        predictions = predict_scenarios(self.model, scoring)
        self.assertEqual(predictions.count(), 6)
        labels = predictions.select(
            "scenario",
            "zone_id",
            "target_hour",
            F.lit(5).cast("bigint").alias("target_pickup_count"),
            F.lit("covered").alias("target_coverage_status"),
        )
        weekly = complete.select(
            *KEYS,
            F.lit(9).cast("bigint").alias("predicted_pickup_count"),
            F.lit(5).cast("bigint").alias("actual_pickup_count"),
        )
        comparison = compare(predictions, labels, weekly).cache()
        rows = {r.zone_id: r for r in comparison.collect()}
        self.assertEqual(rows[1].spread_fallback_prediction, 9.0)
        self.assertEqual(
            rows[1].concentrated_fallback_prediction, rows[1].complete_prediction
        )
        self.assertEqual(rows[2].concentrated_fallback_prediction, 9.0)
        result = summarize(comparison)
        self.assertEqual((result["scored_keys"], result["affected_keys"]), (2, 2))
        self.assertEqual(
            result["overall"]["mae_pickups_per_zone_hour"]["weekly_baseline"], 4.0
        )
        expected = sum(abs(r.spread_prediction - 5) for r in rows.values()) / 2
        self.assertAlmostEqual(
            result["affected"]["mae_pickups_per_zone_hour"]["spread"], expected, 9
        )
        self.assertEqual(replay_example(comparison, scoring)["zone_id"], 2)
        partial = compare(predictions, labels, weekly.where("zone_id = 1"))
        excluded = summarize(partial)
        self.assertEqual(excluded["scored_keys"], 1)
        self.assertEqual(excluded["excluded_by_reason"]["weekly_unavailable"], 1)
        with self.assertRaisesRegex(ValueError, "Duplicate keys"):
            compare(predictions.union(predictions), labels, weekly)


if __name__ == "__main__":
    unittest.main()
