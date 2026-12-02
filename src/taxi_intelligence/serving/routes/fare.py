"""Fare-estimate route and artifact loader."""

import json
import math
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from taxi_intelligence.processing.zones import read_lookup

DEFAULT_ARTIFACT_PATH = Path("artifacts/fare-serving/january-2024/route-medians.json")
DEFAULT_ZONE_LOOKUP_PATH = Path("data/reference/taxi_zones/taxi_zone_lookup.csv")
DEFAULT_ZONE_CONTRACT_PATH = Path("configs/contracts/yellow-january-v1.json")
MEDIAN_METHOD = "Spark percentile_approx (approximate)"


class FareEstimateRequest(BaseModel):
    pickup_zone_id: int = Field(gt=0, strict=True)
    dropoff_zone_id: int = Field(gt=0, strict=True)
    requested_pickup_datetime: datetime


class FareEstimateResponse(BaseModel):
    estimated_fare_usd: float
    currency: Literal["USD"]
    estimator: Literal["route_median"]
    used_overall_median: bool
    requested_time_affects_estimate: Literal[False]


@dataclass(frozen=True)
class FareEstimator:
    route_medians_usd: dict[tuple[int, int], float]
    overall_training_median_usd: float
    geographic_zone_ids: frozenset[int]

    def estimate(self, pickup_zone_id: int, dropoff_zone_id: int) -> tuple[float, bool]:
        route_median = self.route_medians_usd.get((pickup_zone_id, dropoff_zone_id))
        if route_median is None:
            return self.overall_training_median_usd, True
        return route_median, False


def _read_json(path: Path, label: str) -> dict:
    if not path.is_file():
        raise FileNotFoundError(f"{label} file not found: {path}")
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError(f"Invalid {label} JSON at {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"{label} JSON must contain an object: {path}")
    return value


def _positive_finite_number(value, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be a positive finite number")
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise ValueError(f"{label} must be a positive finite number")
    return number


def _route_medians(artifact: dict, artifact_path: Path) -> dict[tuple[int, int], float]:
    if (
        artifact.get("artifact_version") != 1
        or artifact.get("estimator") != "route_median"
        or artifact.get("target") != "fare_amount"
        or artifact.get("currency") != "USD"
        or artifact.get("median_method") != MEDIAN_METHOD
        or artifact.get("median_accuracy") != 1000
    ):
        raise ValueError(f"Unsupported fare estimator artifact: {artifact_path}")
    training = artifact.get("training")
    source = artifact.get("source")
    if not isinstance(training, dict) or not isinstance(source, dict):
        raise ValueError(
            f"Fare artifact is missing source/training metadata: {artifact_path}"
        )
    if (
        training.get("pickup_time_start_inclusive") != "2024-01-01"
        or training.get("pickup_time_end_exclusive") != "2024-01-22"
    ):
        raise ValueError(
            f"Fare artifact has unexpected training dates: {artifact_path}"
        )
    if not isinstance(source.get("zone_lookup_sha256"), str):
        raise ValueError(
            f"Fare artifact is missing TLC lookup identity: {artifact_path}"
        )

    raw_routes = artifact.get("route_medians_usd")
    if not isinstance(raw_routes, dict) or not raw_routes:
        raise ValueError(f"Fare artifact has no route medians: {artifact_path}")
    parsed_routes = {}
    for pickup_key, dropoffs in raw_routes.items():
        try:
            pickup_zone_id = int(pickup_key)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Invalid pickup zone key in {artifact_path}") from exc
        if str(pickup_zone_id) != pickup_key or pickup_zone_id <= 0:
            raise ValueError(f"Invalid pickup zone key in {artifact_path}")
        if not isinstance(dropoffs, dict) or not dropoffs:
            raise ValueError(f"Invalid drop-off routes in {artifact_path}")
        for dropoff_key, value in dropoffs.items():
            try:
                dropoff_zone_id = int(dropoff_key)
            except (TypeError, ValueError) as exc:
                raise ValueError(
                    f"Invalid drop-off zone key in {artifact_path}"
                ) from exc
            if str(dropoff_zone_id) != dropoff_key or dropoff_zone_id <= 0:
                raise ValueError(f"Invalid drop-off zone key in {artifact_path}")
            parsed_routes[(pickup_zone_id, dropoff_zone_id)] = _positive_finite_number(
                value,
                "Route median",
            )
    route_count = artifact.get("route_count")
    if (
        isinstance(route_count, bool)
        or not isinstance(route_count, int)
        or route_count != len(parsed_routes)
    ):
        raise ValueError(
            f"Fare artifact route count does not reconcile: {artifact_path}"
        )
    return parsed_routes


def load_fare_estimator(
    artifact_path: Path = DEFAULT_ARTIFACT_PATH,
    zone_lookup_path: Path = DEFAULT_ZONE_LOOKUP_PATH,
    zone_contract_path: Path = DEFAULT_ZONE_CONTRACT_PATH,
) -> FareEstimator:
    artifact_path = Path(artifact_path)
    zone_lookup_path = Path(zone_lookup_path)
    zone_contract_path = Path(zone_contract_path)
    artifact = _read_json(artifact_path, "Fare estimator artifact")
    route_medians = _route_medians(artifact, artifact_path)
    overall_median = _positive_finite_number(
        artifact.get("overall_training_median_usd"),
        "Overall training median",
    )
    zone_contract = _read_json(zone_contract_path, "TLC zone contract")
    rows, zone_facts = read_lookup(zone_lookup_path, zone_contract)
    if zone_facts["sha256"] != artifact["source"]["zone_lookup_sha256"]:
        raise ValueError(
            "TLC zone lookup hash does not match fare artifact metadata: "
            f"{zone_lookup_path}"
        )
    geographic_zone_ids = frozenset(
        row["LocationID"] for row in rows if row["geographic"]
    )
    if not geographic_zone_ids:
        raise ValueError(f"No geographic TLC zones found in {zone_lookup_path}")
    return FareEstimator(
        route_medians_usd=route_medians,
        overall_training_median_usd=overall_median,
        geographic_zone_ids=geographic_zone_ids,
    )


router = APIRouter(prefix="/fare", tags=["fare"])


@router.post(
    "/estimate",
    response_model=FareEstimateResponse,
    summary="Estimate a pre-trip metered fare",
    description=(
        "Requested pickup datetime is accepted for the form but does not change "
        "the route-median estimate."
    ),
)
def estimate_fare(
    fare_request: FareEstimateRequest,
    request: Request,
) -> FareEstimateResponse:
    estimator = getattr(request.app.state, "fare_estimator", None)
    if estimator is None:
        raise HTTPException(status_code=503, detail="Fare estimator is not initialized")
    for field, zone_id in (
        ("pickup_zone_id", fare_request.pickup_zone_id),
        ("dropoff_zone_id", fare_request.dropoff_zone_id),
    ):
        if zone_id not in estimator.geographic_zone_ids:
            raise HTTPException(
                status_code=422,
                detail={
                    "field": field,
                    "zone_id": zone_id,
                    "message": f"{field} must be a geographic TLC zone ID",
                },
            )
    fare_usd, used_overall_median = estimator.estimate(
        fare_request.pickup_zone_id,
        fare_request.dropoff_zone_id,
    )
    return FareEstimateResponse(
        estimated_fare_usd=fare_usd,
        currency="USD",
        estimator="route_median",
        used_overall_median=used_overall_median,
        requested_time_affects_estimate=False,
    )
