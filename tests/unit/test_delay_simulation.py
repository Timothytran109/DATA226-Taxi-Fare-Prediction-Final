"""Focused fixtures for the January batch delay pilot."""

import tempfile
import unittest
from pathlib import Path

from taxi_intelligence.features import delay_simulation as delay
from taxi_intelligence.ingestion.inspect import create_spark_session


def fixture():
    first = delay.ISSUE_START
    issues = [first, first + delay.HOUR]
    zones = (1, 2, 3, 4)
    cells = {
        (hour, zone): 7
        for issue in issues
        for hour in (
            issue,
            issue - delay.HOUR,
            issue - 2 * delay.HOUR,
            issue - delay.WEEK,
        )
        for zone in zones
    }
    cells[first - delay.HOUR, 1] = 3
    cells[first - delay.HOUR, 2] = 93
    cells[first - delay.HOUR, 3] = 14
    cells[first - delay.HOUR, 4] = None
    cells[first, 1] = 0
    cells[first, 3] = None
    cells[first - delay.WEEK, 3] = None
    return cells, zones, issues


class DelaySimulationTests(unittest.TestCase):
    def test_training_ranking_uses_covered_training_only_and_breaks_ties(self):
        zones = (3, 2, 1, 4)
        cells = {
            (hour, zone): None
            for hour in delay.hours(delay.TRAIN_START, delay.TRAIN_END)
            for zone in zones
        }
        for zone, count in [(1, 20), (2, 20), (3, 25), (4, 3)]:
            cells[delay.TRAIN_START, zone] = count
        cells[delay.TRAIN_END, 4] = 100_000
        cells[delay.ISSUE_START, 4] = 100_000
        self.assertEqual(
            delay.select_training_zones(cells, zones, limit=3),
            ((3, 25), (1, 20), (2, 20)),
        )

    def test_allocation_is_order_invariant_and_never_exceeds_capacity(self):
        capacities = {3: 5, 2: 0, 1: 4}
        options = dict(seed=226, issue_hour=delay.ISSUE_START, scenario="spread")
        sample = delay.allocate(capacities, 7, **options)
        self.assertEqual(sample, delay.allocate({1: 4, 2: 0, 3: 5}, 7, **options))
        self.assertEqual(sum(sample.values()), 7)
        self.assertTrue(all(0 < n <= capacities[z] for z, n in sample.items()))
        self.assertEqual(delay.allocate(capacities, 9, **options), {1: 4, 3: 5})
        self.assertEqual(delay.allocate({}, 0, **options), {})

    def test_matched_shortfalls_missing_zero_and_next_hour_restoration(self):
        cells, zones, issues = fixture()
        first, second = issues
        selected = {1}
        plans = delay.plan_delays(cells, zones, selected, issues)
        self.assertEqual(plans, delay.plan_delays(cells, zones, selected, issues))
        self.assertEqual((plans[0].requested, plans[0].budget), (11, 3))
        self.assertEqual((plans[1].requested, plans[1].budget), (1, 0))
        rows = list(delay.build_rows(cells, zones, plans))
        by_key = {(r.scenario, r.zone_id, r.issue_hour): r for r in rows}
        limited = by_key["concentrated", 1, first]
        following = by_key["concentrated", 1, second]
        self.assertEqual(limited.observed_previous_hour_pickup_count, 0)
        self.assertTrue(limited.simulated_incomplete_history)
        self.assertEqual(limited.delayed_pickup_count, 3)
        self.assertEqual(limited.target_pickup_count, 0)
        self.assertEqual(following.restored_two_hours_ago_pickup_count, 3)
        self.assertEqual(following.observed_previous_hour_pickup_count, 0)
        self.assertEqual(following.previous_hour_coverage_status, "covered")
        self.assertFalse(following.simulated_incomplete_history)
        missing_previous = by_key["spread", 4, first]
        self.assertIsNone(missing_previous.observed_previous_hour_pickup_count)
        self.assertEqual(missing_previous.previous_hour_coverage_status, "missing")
        self.assertEqual(missing_previous.delayed_pickup_count, 0)
        self.assertFalse(missing_previous.simulated_incomplete_history)
        missing_target_weekly = by_key["complete", 3, first]
        self.assertIsNone(missing_target_weekly.target_pickup_count)
        self.assertIsNone(missing_target_weekly.weekly_lag_pickup_count)
        self.assertEqual(missing_target_weekly.weekly_lag_coverage_status, "missing")
        counts, audit = delay.verify_rows(rows, cells, zones, plans, selected)
        self.assertEqual(counts["shortfall_per_treatment"], 9)
        self.assertEqual(counts["restoration_transitions_checked"], 12)
        self.assertEqual(counts["scenarios"]["complete"]["delayed_pickups"], 0)
        self.assertEqual(counts["scenarios"]["spread"]["delayed_pickups"], 3)
        self.assertEqual(counts["scenarios"]["concentrated"]["delayed_pickups"], 3)
        self.assertEqual([row[5] for row in audit], [8, 1])

    def test_readback_rejects_duplicate_changed_target_and_broken_restoration(self):
        cells, zones, issues = fixture()
        selected = {1}
        plans = delay.plan_delays(cells, zones, selected, issues)
        rows = list(delay.build_rows(cells, zones, plans))
        with self.assertRaisesRegex(ValueError, "Duplicate scenario key"):
            delay.verify_rows([*rows, rows[0]], cells, zones, plans, selected)
        with self.assertRaisesRegex(ValueError, "Source target"):
            delay.verify_rows(
                [rows[0]._replace(target_pickup_count=99), *rows[1:]],
                cells,
                zones,
                plans,
                selected,
            )
        rows[-1] = rows[-1]._replace(restored_two_hours_ago_pickup_count=0)
        with self.assertRaisesRegex(ValueError, "Next-hour restoration"):
            delay.verify_rows(rows, cells, zones, plans, selected)

    def test_exact_input_report_is_required(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / delay.INPUT_BATCH
            with self.assertRaisesRegex(
                FileNotFoundError, "Pinned hourly report or Parquet directory missing"
            ):
                delay.verify_input_files(Path(temp))
            (folder / "hourly").mkdir(parents=True)
            (folder / "report.json").write_text("{}", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "checksum mismatch"):
                delay.verify_input_files(Path(temp))

    def test_spark_parquet_preserves_ntz_and_excludes_targets_from_scoring(self):
        cells, zones, issues = fixture()
        selected = {1}
        plans = delay.plan_delays(cells, zones, selected, issues)
        spark = create_spark_session("delay-simulation-fixture")
        try:
            spark.sparkContext.setLogLevel("ERROR")
            spark.conf.set("spark.sql.session.timeZone", "America/Los_Angeles")
            spark.conf.set("spark.sql.shuffle.partitions", "2")
            with tempfile.TemporaryDirectory() as temp:
                folder = Path(temp)
                frame = spark.createDataFrame(
                    delay.build_rows(cells, zones, plans), delay.SCHEMA
                )
                frame.write.parquet(str(folder / "scenarios"))
                scoring = frame.select(*delay.SCORING_SCHEMA.fieldNames())
                scoring.write.parquet(str(folder / "scoring"))
                evidence = delay.verify_outputs(
                    spark, folder, cells, zones, plans, selected
                )
                self.assertEqual(evidence["counts"]["rows"], 24)
                saved = spark.read.parquet(str(folder / "scenarios"))
                self.assertEqual(
                    saved.schema["target_pickup_count"].metadata["role"],
                    "evaluation_only",
                )
                self.assertEqual(
                    saved.schema["issue_hour"].dataType.simpleString(), "timestamp_ntz"
                )
                score_fields = spark.read.parquet(str(folder / "scoring")).columns
                self.assertNotIn("target_pickup_count", score_fields)
                self.assertNotIn("target_coverage_status", score_fields)
                self.assertNotIn("delayed_pickup_count", score_fields)
        finally:
            spark.stop()


if __name__ == "__main__":
    unittest.main()
