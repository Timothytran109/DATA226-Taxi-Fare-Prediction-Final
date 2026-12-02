"""Checks for replay clock gating and scoped state."""

import json
import tempfile
import unittest
from pathlib import Path

from taxi_intelligence.ingestion.inspect import create_spark_session
from taxi_intelligence.replay import january_midtown as replay


class MidtownReplayTests(unittest.TestCase):
    def test_cutoff_uses_only_available_and_closed_pickup_hours(self):
        spark = create_spark_session("midtown-cutoff-fixture")
        try:
            spark.sparkContext.setLogLevel("ERROR")
            spark.conf.set("spark.sql.session.timeZone", "America/Los_Angeles")
            spark.conf.set("spark.sql.shuffle.partitions", "2")
            initial, restored = replay.events_for_case((455, 580, 606), 179)
            records = initial + restored
            self.assertEqual(len({r["event_id"] for r in records}), 6)
            self.assertTrue(all(r["simulated_delay"] for r in records))
            unfinished_target = replay.make_event(
                "unfinished-target",
                "aggregate_pickup_delta",
                replay.ISSUE,
                pickup_hour=replay.ISSUE,
                count=99,
            )
            frame = spark.createDataFrame(
                [(json.dumps(event),) for event in records + [unfinished_target]],
                "payload string",
            )
            # Even with a later arrival already in the fixture, 19:00 sees only 455.
            self.assertEqual(replay.assemble(frame, replay.ISSUE), (455, 580, 606))
            full_log = spark.createDataFrame(
                [(json.dumps(event),) for event in records], "payload string"
            )
            self.assertEqual(
                replay.assemble(full_log, replay.ISSUE + replay.HOUR), (634, 580, 606)
            )
        finally:
            spark.stop()

    def test_forecast_write_once_and_scoped_reset(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            untouched = root / "other-data"
            untouched.mkdir()
            path = replay.state_path(root)
            path.mkdir()
            forecast = path / "forecast.json"
            replay.write_json_once(forecast, {"prediction": 497.4})
            original = forecast.read_bytes()
            with self.assertRaises(FileExistsError):
                replay.write_json_once(forecast, {"prediction": 606})
            self.assertEqual(forecast.read_bytes(), original)
            self.assertEqual(replay.reset(root), path)
            self.assertFalse(path.exists())
            self.assertTrue(untouched.is_dir())
            path.symlink_to(untouched, target_is_directory=True)
            with self.assertRaisesRegex(ValueError, "symlink"):
                replay.reset(root)
            self.assertTrue(untouched.is_dir())


if __name__ == "__main__":
    unittest.main()
