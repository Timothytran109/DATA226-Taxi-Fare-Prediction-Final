"""HTTP client for the fare estimate API."""

import json
import math
from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


class FareAPIError(RuntimeError):
    """Raised when the fare API cannot provide a valid estimate."""


@dataclass(frozen=True)
class FareEstimate:
    estimated_fare_usd: float
    currency: Literal["USD"]
    estimator: Literal["route_median"]
    used_overall_median: bool
    requested_time_affects_estimate: Literal[False]


def _http_error_detail(body: bytes) -> str:
    try:
        payload = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return "The API did not provide an error detail."
    detail = payload.get("detail") if isinstance(payload, dict) else None
    if isinstance(detail, dict) and isinstance(detail.get("message"), str):
        return detail["message"]
    if isinstance(detail, str):
        return detail
    return "The API did not provide an error detail."


def _validate_response(payload: object) -> FareEstimate:
    if not isinstance(payload, dict):
        raise FareAPIError("Fare API returned an invalid response object.")
    fare = payload.get("estimated_fare_usd")
    if (
        isinstance(fare, bool)
        or not isinstance(fare, (int, float))
        or not math.isfinite(float(fare))
        or float(fare) < 0
    ):
        raise FareAPIError("Fare API response has an invalid estimated fare.")
    if (
        payload.get("currency") != "USD"
        or payload.get("estimator") != "route_median"
        or not isinstance(payload.get("used_overall_median"), bool)
        or payload.get("requested_time_affects_estimate") is not False
    ):
        raise FareAPIError("Fare API response is missing expected estimator fields.")
    return FareEstimate(
        estimated_fare_usd=float(fare),
        currency="USD",
        estimator="route_median",
        used_overall_median=payload["used_overall_median"],
        requested_time_affects_estimate=False,
    )


def request_fare_estimate(
    api_base_url: str,
    pickup_zone_id: int,
    dropoff_zone_id: int,
    requested_pickup_datetime: datetime,
    timeout_seconds: float = 10.0,
) -> FareEstimate:
    try:
        parsed_url = urlsplit(api_base_url)
    except ValueError as exc:
        raise FareAPIError("Fare API base URL is invalid.") from exc
    if parsed_url.scheme not in {"http", "https"} or not parsed_url.netloc:
        raise FareAPIError("Fare API base URL must be an absolute HTTP(S) URL.")
    request = Request(
        f"{api_base_url.rstrip('/')}/fare/estimate",
        data=json.dumps(
            {
                "pickup_zone_id": pickup_zone_id,
                "dropoff_zone_id": dropoff_zone_id,
                "requested_pickup_datetime": requested_pickup_datetime.isoformat(),
            }
        ).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=timeout_seconds) as response:
            response_body = response.read()
    except HTTPError as exc:
        detail = _http_error_detail(exc.read())
        raise FareAPIError(
            f"Fare API rejected the request (HTTP {exc.code}): {detail}"
        ) from exc
    except URLError as exc:
        raise FareAPIError(f"Fare API is unavailable: {exc.reason}") from exc
    except TimeoutError as exc:
        raise FareAPIError("Fare API request timed out.") from exc
    except OSError as exc:
        raise FareAPIError(f"Fare API request failed: {exc}") from exc
    try:
        payload = json.loads(response_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise FareAPIError("Fare API returned invalid JSON.") from exc
    return _validate_response(payload)
