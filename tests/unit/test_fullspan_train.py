"""Unit tests for the full-span training helpers (no Spark session needed)."""

from __future__ import annotations

import unittest
from datetime import datetime

try:
    from taxi_intelligence.models import fullspan_train
except ImportError as error:  # pragma: no cover - pyspark missing in this env
    fullspan_train = None
    IMPORT_ERROR = error


@unittest.skipIf(fullspan_train is None, "pyspark is required to import the module")
class FullspanHelperTests(unittest.TestCase):
    def test_month_of_parses_tlc_file_names(self):
        self.assertEqual(fullspan_train.month_of("/x/yellow_tripdata_2023-07.parquet"), "2023-07")
        with self.assertRaises(ValueError):
            fullspan_train.month_of("/x/green_tripdata_2023-07.parquet")

    def test_month_window_rolls_over_december(self):
        self.assertEqual(
            fullspan_train.month_window("2023-12"),
            (datetime(2023, 12, 1), datetime(2024, 1, 1)),
        )
        self.assertEqual(
            fullspan_train.month_window("2024-02"),
            (datetime(2024, 2, 1), datetime(2024, 3, 1)),
        )

    def test_epoch_hour_counts_hours_since_1970(self):
        self.assertEqual(fullspan_train.epoch_hour(datetime(1970, 1, 1, 5)), 5)
        self.assertEqual(
            fullspan_train.epoch_hour(datetime(2024, 1, 2)) - fullspan_train.epoch_hour(datetime(2024, 1, 1)),
            24,
        )

    def test_check_contiguous_rejects_gaps(self):
        fullspan_train.check_contiguous(["2023-11", "2023-12", "2024-01"])
        with self.assertRaises(ValueError):
            fullspan_train.check_contiguous(["2023-11", "2024-01"])

    def test_split_is_chronological_and_contiguous(self):
        self.assertEqual(fullspan_train.TRAIN[1], fullspan_train.VALIDATION[0])
        self.assertEqual(fullspan_train.VALIDATION[1], fullspan_train.TEST[0])
        self.assertEqual(fullspan_train.TRAIN, (datetime(2023, 1, 1), datetime(2024, 1, 1)))


if __name__ == "__main__":
    unittest.main()
