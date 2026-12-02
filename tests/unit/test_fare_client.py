"""Tests for the Streamlit fare API client."""

import json
import unittest
from datetime import datetime
from email.message import Message
from io import BytesIO
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from taxi_intelligence.dashboard.fare_client import (
    FareAPIError,
    request_fare_estimate,
)


class FareClientTests(unittest.TestCase):
    def test_returns_estimate_from_api_response(self):
        response_body = json.dumps(
            {
                "estimated_fare_usd": 12.8,
                "currency": "USD",
                "estimator": "route_median",
                "used_overall_median": True,
                "requested_time_affects_estimate": False,
            }
        ).encode("utf-8")
        requested_pickup = datetime(2024, 1, 25, 12, 30)

        with patch(
            "taxi_intelligence.dashboard.fare_client.urlopen",
            return_value=BytesIO(response_body),
        ) as urlopen:
            estimate = request_fare_estimate(
                "http://127.0.0.1:8000/",
                1,
                2,
                requested_pickup,
            )

        self.assertEqual(estimate.estimated_fare_usd, 12.8)
        self.assertTrue(estimate.used_overall_median)
        request = urlopen.call_args.args[0]
        self.assertEqual(request.full_url, "http://127.0.0.1:8000/fare/estimate")
        self.assertEqual(
            json.loads(request.data),
            {
                "pickup_zone_id": 1,
                "dropoff_zone_id": 2,
                "requested_pickup_datetime": "2024-01-25T12:30:00",
            },
        )

    def test_http_and_connection_errors_are_explicit(self):
        http_error = HTTPError(
            "http://127.0.0.1:8000/fare/estimate",
            422,
            "Unprocessable Entity",
            Message(),
            BytesIO(b'{"detail":{"message":"dropoff_zone_id must be geographic"}}'),
        )
        with (
            patch(
                "taxi_intelligence.dashboard.fare_client.urlopen",
                side_effect=http_error,
            ),
            self.assertRaisesRegex(FareAPIError, "422.*must be geographic"),
        ):
            request_fare_estimate(
                "http://127.0.0.1:8000",
                1,
                264,
                datetime(2024, 1, 25, 12, 30),
            )

        with (
            patch(
                "taxi_intelligence.dashboard.fare_client.urlopen",
                side_effect=URLError("Connection refused"),
            ),
            self.assertRaisesRegex(FareAPIError, "Fare API is unavailable"),
        ):
            request_fare_estimate(
                "http://127.0.0.1:8000",
                1,
                2,
                datetime(2024, 1, 25, 12, 30),
            )


if __name__ == "__main__":
    unittest.main()
