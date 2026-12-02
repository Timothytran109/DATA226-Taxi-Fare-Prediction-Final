"""Standalone Streamlit view for saved historical demand forecasts."""

import json
import math
from datetime import date, datetime, time
from typing import Literal, TypedDict
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import urlopen

DEFAULT_API_BASE_URL = "http://127.0.0.1:8001"
API_BASE_URL_ENV = "TAXI_DEMAND_API_BASE_URL"


class CompleteHistory(TypedDict):
    simulated: Literal[False]
    previous_hour_pickups_seen: int
    model_prediction: float


class SimulatedDelay(TypedDict):
    simulated: Literal[True]
    incomplete_history_flag: bool
    previous_hour_pickups_seen: int
    model_prediction: float
    fallback_prediction: float


class HistoricalComparison(TypedDict):
    label: str
    scoring_batch: str
    complete_history: CompleteHistory
    spread_delay: SimulatedDelay
    concentrated_delay: SimulatedDelay


class DemandForecast(TypedDict):
    zone_id: int
    issue_hour: str
    target_hour: str
    predicted_pickups: int
    forecast_method: Literal["weekly_baseline"]
    actual_pickups: int
    historical_comparison: HistoricalComparison


class DemandForecastError(RuntimeError):
    """Raised when the demand API cannot provide a valid saved result."""


def _object(value: object, label: str) -> dict:
    if not isinstance(value, dict):
        raise DemandForecastError(
            f"Demand API response field {label} must be an object."
        )
    return value


def _nonnegative_integer(value: object, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise DemandForecastError(
            f"Demand API response field {label} must be a nonnegative integer."
        )
    return value


def _nonnegative_number(value: object, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise DemandForecastError(
            f"Demand API response field {label} must be a finite nonnegative number."
        )
    number = float(value)
    if not math.isfinite(number) or number < 0:
        raise DemandForecastError(
            f"Demand API response field {label} must be a finite nonnegative number."
        )
    return number


def _error_detail(body: bytes) -> str:
    try:
        payload = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        detail = body.decode("utf-8", errors="replace").strip()
        return detail or "The API did not provide an error detail."

    detail = payload.get("detail") if isinstance(payload, dict) else None
    if isinstance(detail, str):
        return detail
    if isinstance(detail, list):
        messages = [
            f"{'.'.join(str(part) for part in item.get('loc', []))}: {item['msg']}"
            for item in detail
            if isinstance(item, dict) and isinstance(item.get("msg"), str)
        ]
        if messages:
            return "; ".join(messages)
    if detail is not None:
        return json.dumps(detail, ensure_ascii=False)
    return "The API did not provide an error detail."


def _parse_delay(value: object, label: str) -> SimulatedDelay:
    delay = _object(value, label)
    if delay.get("simulated") is not True:
        raise DemandForecastError(
            f"Demand API response field {label}.simulated is invalid."
        )
    incomplete = delay.get("incomplete_history_flag")
    if not isinstance(incomplete, bool):
        raise DemandForecastError(
            f"Demand API response field {label}.incomplete_history_flag is invalid."
        )
    return {
        "simulated": True,
        "incomplete_history_flag": incomplete,
        "previous_hour_pickups_seen": _nonnegative_integer(
            delay.get("previous_hour_pickups_seen"),
            f"{label}.previous_hour_pickups_seen",
        ),
        "model_prediction": _nonnegative_number(
            delay.get("model_prediction"),
            f"{label}.model_prediction",
        ),
        "fallback_prediction": _nonnegative_number(
            delay.get("fallback_prediction"),
            f"{label}.fallback_prediction",
        ),
    }


def _parse_forecast(
    payload: object,
    zone_id: int,
    target_hour: str,
) -> DemandForecast:
    response = _object(payload, "root")
    response_zone_id = _nonnegative_integer(response.get("zone_id"), "zone_id")
    if response_zone_id != zone_id:
        raise DemandForecastError(
            "Demand API response zone does not match the request."
        )
    if (
        response.get("issue_hour") != target_hour
        or response.get("target_hour") != target_hour
    ):
        raise DemandForecastError(
            "Demand API response hour does not match the request."
        )
    if response.get("forecast_method") != "weekly_baseline":
        raise DemandForecastError(
            "Demand API response has an unsupported forecast method."
        )

    comparison = _object(response.get("historical_comparison"), "historical_comparison")
    complete = _object(
        comparison.get("complete_history"),
        "historical_comparison.complete_history",
    )
    if complete.get("simulated") is not False:
        raise DemandForecastError(
            "Demand API response complete-history result must not be simulated."
        )
    label = comparison.get("label")
    scoring_batch = comparison.get("scoring_batch")
    if not isinstance(label, str) or not isinstance(scoring_batch, str):
        raise DemandForecastError("Demand API response is missing comparison metadata.")

    return {
        "zone_id": zone_id,
        "issue_hour": target_hour,
        "target_hour": target_hour,
        "predicted_pickups": _nonnegative_integer(
            response.get("predicted_pickups"),
            "predicted_pickups",
        ),
        "forecast_method": "weekly_baseline",
        "actual_pickups": _nonnegative_integer(
            response.get("actual_pickups"),
            "actual_pickups",
        ),
        "historical_comparison": {
            "label": label,
            "scoring_batch": scoring_batch,
            "complete_history": {
                "simulated": False,
                "previous_hour_pickups_seen": _nonnegative_integer(
                    complete.get("previous_hour_pickups_seen"),
                    "complete_history.previous_hour_pickups_seen",
                ),
                "model_prediction": _nonnegative_number(
                    complete.get("model_prediction"),
                    "complete_history.model_prediction",
                ),
            },
            "spread_delay": _parse_delay(
                comparison.get("spread_delay"),
                "spread_delay",
            ),
            "concentrated_delay": _parse_delay(
                comparison.get("concentrated_delay"),
                "concentrated_delay",
            ),
        },
    }


def request_demand_forecast(
    api_base_url: str,
    zone_id: int,
    target_hour: datetime,
    timeout_seconds: float = 10.0,
) -> DemandForecast:
    if isinstance(zone_id, bool) or not isinstance(zone_id, int) or zone_id <= 0:
        raise DemandForecastError("Zone ID must be a positive integer.")
    if (
        target_hour.tzinfo is not None
        or target_hour.minute != 0
        or target_hour.second != 0
        or target_hour.microsecond != 0
    ):
        raise DemandForecastError(
            "Target hour must be an hour-aligned datetime with no timezone."
        )
    try:
        parsed_url = urlsplit(api_base_url)
    except ValueError as exc:
        raise DemandForecastError("Demand API base URL is invalid.") from exc
    if parsed_url.scheme not in {"http", "https"} or not parsed_url.netloc:
        raise DemandForecastError(
            "Demand API base URL must be an absolute HTTP(S) URL."
        )

    target_hour_text = target_hour.strftime("%Y-%m-%dT%H:%M:%S")
    query = urlencode({"zone_id": zone_id, "target_hour": target_hour_text})
    endpoint = f"{api_base_url.rstrip('/')}/demand/forecast?{query}"
    try:
        with urlopen(endpoint, timeout=timeout_seconds) as response:
            response_body = response.read()
    except HTTPError as exc:
        detail = _error_detail(exc.read())
        raise DemandForecastError(
            f"Demand API returned HTTP {exc.code}: {detail}"
        ) from exc
    except URLError as exc:
        raise DemandForecastError(f"Demand API is unavailable: {exc.reason}") from exc
    except TimeoutError as exc:
        raise DemandForecastError("Demand API request timed out.") from exc
    except OSError as exc:
        raise DemandForecastError(f"Demand API request failed: {exc}") from exc

    try:
        payload = json.loads(response_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise DemandForecastError("Demand API returned invalid JSON.") from exc
    return _parse_forecast(payload, zone_id, target_hour_text)


def _comparison_rows(forecast: DemandForecast) -> list[dict[str, object]]:
    comparison = forecast["historical_comparison"]
    complete = comparison["complete_history"]
    rows: list[dict[str, object]] = [
        {
            "Scenario": "Complete history",
            "History": "Complete, not simulated",
            "Previous-hour pickups seen": complete["previous_hour_pickups_seen"],
            "Model forecast": round(complete["model_prediction"], 2),
            "Weekly fallback": None,
            "Fallback used": "No",
        }
    ]
    for label, scenario in (
        ("Spread delay (simulated)", comparison["spread_delay"]),
        (
            "Concentrated delay (simulated)",
            comparison["concentrated_delay"],
        ),
    ):
        rows.append(
            {
                "Scenario": label,
                "History": (
                    "Incomplete" if scenario["incomplete_history_flag"] else "Complete"
                ),
                "Previous-hour pickups seen": scenario["previous_hour_pickups_seen"],
                "Model forecast": round(scenario["model_prediction"], 2),
                "Weekly fallback": round(scenario["fallback_prediction"], 2),
                "Fallback used": (
                    "Yes" if scenario["incomplete_history_flag"] else "No"
                ),
            }
        )
    return rows


def main() -> None:
    import os

    import streamlit as st

    st.set_page_config(page_title="NYC Taxi Historical Demand")
    st.title("NYC Taxi Historical Demand")
    st.caption("Saved historical forecasts and simulated-delay comparisons.")
    api_base_url = os.getenv(API_BASE_URL_ENV, DEFAULT_API_BASE_URL)
    st.caption(f"Demand API: {api_base_url}")

    with st.form("historical_demand_forecast"):
        zone_id = st.number_input(
            "Geographic zone ID",
            min_value=1,
            value=161,
            step=1,
        )
        target_date = st.date_input(
            "Historical target-hour date",
            value=date(2024, 1, 25),
        )
        target_time = st.time_input(
            "Historical target hour (source clock; no timezone)",
            value=time(19, 0),
        )
        submitted = st.form_submit_button("Load historical forecast")

    if not submitted:
        return

    target_hour = datetime.combine(target_date, target_time)
    try:
        forecast = request_demand_forecast(
            api_base_url,
            int(zone_id),
            target_hour,
        )
    except DemandForecastError as exc:
        st.error(f"Could not load demand result: {exc}")
        return

    st.subheader(f"Zone {forecast['zone_id']} - {forecast['target_hour']}")
    forecast_column, actual_column = st.columns(2)
    forecast_column.metric(
        "Weekly forecast pickups",
        forecast["predicted_pickups"],
    )
    actual_column.metric(
        "Historical actual pickups",
        forecast["actual_pickups"],
    )
    st.caption(
        f"Forecast method: {forecast['forecast_method']}. "
        "Historical actual is shown separately and is known only in hindsight."
    )

    comparison = forecast["historical_comparison"]
    st.caption(comparison["label"])
    st.caption(f"Scoring batch: {comparison['scoring_batch']}")
    st.subheader("Model and simulated-delay comparison")
    st.table(_comparison_rows(forecast))


if __name__ == "__main__":
    main()
