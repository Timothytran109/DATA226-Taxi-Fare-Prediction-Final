"""Read-only historical demand forecast route."""

import re
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import AfterValidator, BaseModel

from taxi_intelligence.serving.demand_results import DemandResults

HOUR_PATTERN = r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:00:00"
COMPARISON_LABEL = (
    "Historical replay comparison. Spread and concentrated delays and their "
    "incomplete-history flags are simulated."
)


class CompleteHistory(BaseModel):
    simulated: Literal[False]
    previous_hour_pickups_seen: int
    model_prediction: float


class SimulatedDelay(BaseModel):
    simulated: Literal[True]
    incomplete_history_flag: bool
    previous_hour_pickups_seen: int
    model_prediction: float
    fallback_prediction: float


class HistoricalComparison(BaseModel):
    label: str
    scoring_batch: str
    complete_history: CompleteHistory
    spread_delay: SimulatedDelay
    concentrated_delay: SimulatedDelay


class DemandForecast(BaseModel):
    zone_id: int
    issue_hour: datetime
    target_hour: datetime
    predicted_pickups: int
    forecast_method: Literal["weekly_baseline"]
    actual_pickups: int
    historical_comparison: HistoricalComparison


def parse_hour(value: str) -> datetime:
    if not re.fullmatch(HOUR_PATTERN, value):
        raise ValueError("expected YYYY-MM-DDTHH:00:00 with no timezone offset")
    return datetime.fromisoformat(value)


def _forecast(row, scoring_batch):
    def delay(name):
        return SimulatedDelay(
            simulated=True,
            incomplete_history_flag=row[f"{name}_flag"],
            previous_hour_pickups_seen=row[f"{name}_previous_count"],
            model_prediction=row[f"{name}_prediction"],
            fallback_prediction=row[f"{name}_fallback_prediction"],
        )

    return DemandForecast(
        zone_id=row["zone_id"],
        # The scoring contract defines the issue hour as the start of the target hour.
        issue_hour=row["target_hour"],
        target_hour=row["target_hour"],
        predicted_pickups=row["weekly_prediction"],
        forecast_method="weekly_baseline",
        actual_pickups=row["actual_pickup_count"],
        historical_comparison=HistoricalComparison(
            label=COMPARISON_LABEL,
            scoring_batch=scoring_batch,
            complete_history=CompleteHistory(
                simulated=False,
                previous_hour_pickups_seen=row["complete_previous_count"],
                model_prediction=row["complete_prediction"],
            ),
            spread_delay=delay("spread"),
            concentrated_delay=delay("concentrated"),
        ),
    )


def create_demand_router(results: DemandResults) -> APIRouter:
    router = APIRouter(prefix="/demand", tags=["demand"])

    @router.get(
        "/forecast",
        response_model=DemandForecast,
        responses={404: {"description": "No saved result for this zone and hour"}},
    )
    def forecast(
        zone_id: Annotated[int, Query(description="Geographic TLC pickup zone ID")],
        target_hour: Annotated[
            str,
            AfterValidator(parse_hour),
            Query(description="Start of the hour in the source clock, no timezone"),
        ],
    ):
        if zone_id not in results.zones:
            raise HTTPException(
                422,
                detail=[
                    {
                        "type": "value_error",
                        "loc": ["query", "zone_id"],
                        "msg": "Not a geographic zone ID in the saved results",
                        "input": zone_id,
                    }
                ],
            )
        row = results.rows.get((zone_id, target_hour))
        if row is None:
            raise HTTPException(
                404,
                detail=f"No saved demand result for zone {zone_id} at "
                f"{target_hour.isoformat()}",
            )
        return _forecast(row, results.scoring_batch)

    return router
