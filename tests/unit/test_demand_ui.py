"""Fixture-backed tests for the standalone demand dashboard's API client."""

import json
import unittest
from datetime import datetime
from email.message import Message
from io import BytesIO
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit

from taxi_intelligence.dashboard.demand_app import (
    DemandForecastError,
    _comparison_rows,
    request_demand_forecast,
)

EXAMPLE_RESPONSE = {
    "zone_id": 161,
    "issue_hour": "2024-01-25T19:00:00",
    "target_hour": "2024-01-25T19:00:00",
    "predicted_pickups": 606,
    "forecast_method": "weekly_baseline",
    "actual_pickups": 533,
    "historical_comparison": {
        "label": (
            "Historical replay comparison. Spread and concentrated delays and "
            "their incomplete-history flags are simulated."
        ),
        "scoring_batch": "batch=12e73454fb110b990a465052",
        "complete_history": {
            "simulated": False,
            "previous_hour_pickups_seen": 634,
            "model_prediction": 632.9620310990128,
        },
        "spread_delay": {
            "simulated": True,
            "incomplete_history_flag": True,
            "previous_hour_pickups_seen": 579,
            "model_prediction": 591.3218327726009,
            "fallback_prediction": 606.0,
        },
        "concentrated_delay": {
            "simulated": True,
            "incomplete_history_flag": True,
            "previous_hour_pickups_seen": 455,
            "model_prediction": 497.4421129094179,
            "fallback_prediction": 606.0,
        },
    },
}


class DemandDashboardClientTests(unittest.TestCase):
    def test_request_uses_source_clock_and_preserves_complete_response(self):
        body = json.dumps(EXAMPLE_RESPONSE).encode("utf-8")
        with patch(
            "taxi_intelligence.dashboard.demand_app.urlopen",
            return_value=BytesIO(body),
        ) as urlopen:
            forecast = request_demand_forecast(
                "http://127.0.0.1:8001/",
                161,
                datetime(2024, 1, 25, 19, 0),
            )

        request_url = urlopen.call_args.args[0]
        self.assertEqual(
            urlsplit(request_url).path,
            "/demand/forecast",
        )
        self.assertEqual(
            parse_qs(urlsplit(request_url).query),
            {
                "zone_id": ["161"],
                "target_hour": ["2024-01-25T19:00:00"],
            },
        )
        self.assertEqual(forecast["predicted_pickups"], 606)
        self.assertEqual(forecast["actual_pickups"], 533)
        rows = _comparison_rows(forecast)
        self.assertEqual(rows[0]["Model forecast"], 632.96)
        self.assertEqual(rows[1]["Weekly fallback"], 606.0)
        self.assertEqual(rows[1]["Fallback used"], "Yes")
        self.assertEqual(rows[2]["Scenario"], "Concentrated delay (simulated)")

    def test_missing_result_and_unreachable_api_are_explicit_errors(self):
        not_found = HTTPError(
            "http://127.0.0.1:8001/demand/forecast",
            404,
            "Not Found",
            Message(),
            BytesIO(
                b'{"detail":"No saved demand result for zone 161 at '
                b'2024-01-24T23:00:00"}'
            ),
        )
        with (
            patch(
                "taxi_intelligence.dashboard.demand_app.urlopen",
                side_effect=not_found,
            ),
            self.assertRaisesRegex(
                DemandForecastError,
                "HTTP 404: No saved demand result",
            ),
        ):
            request_demand_forecast(
                "http://127.0.0.1:8001",
                161,
                datetime(2024, 1, 24, 23, 0),
            )

        with (
            patch(
                "taxi_intelligence.dashboard.demand_app.urlopen",
                side_effect=URLError("Connection refused"),
            ),
            self.assertRaisesRegex(DemandForecastError, "Demand API is unavailable"),
        ):
            request_demand_forecast(
                "http://127.0.0.1:8001",
                161,
                datetime(2024, 1, 25, 19, 0),
            )

    def test_invalid_api_response_is_rejected(self):
        with (
            patch(
                "taxi_intelligence.dashboard.demand_app.urlopen",
                return_value=BytesIO(b"{}"),
            ),
            self.assertRaisesRegex(
                DemandForecastError,
                "field zone_id must be a nonnegative integer",
            ),
        ):
            request_demand_forecast(
                "http://127.0.0.1:8001",
                161,
                datetime(2024, 1, 25, 19, 0),
            )


if __name__ == "__main__":
    unittest.main()
