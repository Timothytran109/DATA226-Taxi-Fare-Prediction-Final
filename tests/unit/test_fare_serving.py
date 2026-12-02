"""Exported fare route lookup and unseen-route fallback behavior."""

import unittest

from taxi_intelligence.models.fare_serving import estimate_from_export


class FareServingTests(unittest.TestCase):
    def test_known_route_and_unseen_route_use_exported_medians(self):
        artifact = {
            "overall_training_median_usd": 12.8,
            "route_medians_usd": {
                "1": {"2": 18.5},
                "2": {"1": 24.0},
            },
        }

        self.assertEqual(estimate_from_export(artifact, 1, 2), 18.5)
        self.assertEqual(estimate_from_export(artifact, 1, 3), 12.8)
        self.assertEqual(estimate_from_export(artifact, 3, 1), 12.8)


if __name__ == "__main__":
    unittest.main()
