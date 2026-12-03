"""Demo API for the models trained on the full 14-month dataset (~6.4 GB).

Serves what ``models/fullspan_train.py`` produced. Nothing is retrained here:

* **Demand:** the held-out January/February 2024 next-hour forecasts from the
  zone-hour models trained on all of 2023, next to the pickups that actually
  happened. The served model is the linear regression, the best demand model
  on the held-out months.
* **Fare:** estimates from the 2023 route medians (the best fare model), with
  the 2023 overall median as the fallback for routes never seen in training.

Run from the repository root (API environment, ``requirements.api.lock``)::

    PYTHONPATH=src .venv/bin/python -m taxi_intelligence.serving.fullspan_app
"""

from __future__ import annotations

import argparse
import csv
import json
import os
from datetime import date, datetime
from pathlib import Path

import pyarrow.parquet as pq
import uvicorn
from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field

DEFAULT_ARTIFACTS = Path("artifacts/fullspan-2023")
DEFAULT_ZONE_LOOKUP = Path("data/reference/taxi_zones/taxi_zone_lookup.csv")
ARTIFACTS_ENV = "TAXI_FULLSPAN_ARTIFACTS"
LOOKUP_ENV = "TAXI_ZONE_LOOKUP_PATH"
DEFAULT_PORT = 8010

MODELS = ["weekly_baseline_pred", "previous_hour_pred", "linear_regression_pred", "gbt_pred"]
SERVED_DEMAND_MODEL = "linear_regression_pred"
TEST_START = datetime(2024, 2, 1)  # validation = January 2024, test = February 2024


class FareEstimateRequest(BaseModel):
    pickup_zone_id: int = Field(gt=0, strict=True)
    dropoff_zone_id: int = Field(gt=0, strict=True)


def _read_zone_names(path: Path) -> dict[int, dict[str, str]]:
    with path.open(encoding="utf-8-sig") as handle:
        return {
            int(row["LocationID"]): {"zone": row["Zone"].strip(), "borough": row["Borough"].strip()}
            for row in csv.DictReader(handle)
        }


class FullspanResults:
    """Loads the full-span artifacts once and answers lookups from memory."""

    def __init__(self, artifacts: Path, zone_lookup: Path):
        self.report = json.loads((artifacts / "report.json").read_text(encoding="utf-8"))
        self.zone_names = _read_zone_names(zone_lookup)

        fare = json.loads((artifacts / "fare" / "route-medians.json").read_text(encoding="utf-8"))
        self.overall_fare = float(fare["overall_training_median_usd"])
        self.route_medians = {
            (int(pickup), int(dropoff)): float(value)
            for pickup, dropoffs in fare["route_medians_usd"].items()
            for dropoff, value in dropoffs.items()
        }

        table = pq.read_table(artifacts / "demand" / "predictions").to_pydict()
        self.columns = {name: table[name] for name in ["actual_pickups", *MODELS]}
        self.hours = table["target_hour"]
        self.index: dict[tuple[int, datetime], int] = {}
        self.days: dict[tuple[int, date], list[int]] = {}
        for position, (zone_id, hour) in enumerate(zip(table["zone_id"], self.hours, strict=True)):
            self.index[(int(zone_id), hour)] = position
            self.days.setdefault((int(zone_id), hour.date()), []).append(position)
        for positions in self.days.values():
            positions.sort(key=lambda p: self.hours[p])
        self.zone_ids = sorted({zone for zone, _ in self.index})
        self.first_hour = min(self.hours)
        self.last_hour = max(self.hours)

    def zone(self, zone_id: int) -> dict:
        names = self.zone_names.get(zone_id, {"zone": f"Zone {zone_id}", "borough": "Unknown"})
        return {"zone_id": zone_id, **names}

    def row(self, position: int) -> dict:
        hour = self.hours[position]
        values = {name: float(self.columns[name][position]) for name in self.columns}
        return {
            "target_hour": hour.isoformat(),
            "split": "test (February 2024)" if hour >= TEST_START else "validation (January 2024)",
            "actual_pickups": values["actual_pickups"],
            "predictions": {name.removesuffix("_pred"): values[name] for name in MODELS},
        }


def create_app(results: FullspanResults) -> FastAPI:
    app = FastAPI(
        title="NYC Taxi Intelligence — full-span models",
        description="Models trained on all of 2023 (14-month, ~6.4 GB dataset); held-out 2024 predictions.",
    )

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/fullspan/summary")
    def summary():
        report = results.report
        dataset = {k: v for k, v in report["dataset"].items() if k != "files"}
        return {
            "dataset": dataset,
            "split": report["split"],
            "served_models": {
                "demand": SERVED_DEMAND_MODEL.removesuffix("_pred"),
                "fare": "route_median (2023)",
            },
            "fare": {
                "train_rows": report["fare"]["train_rows"],
                "validation": report["fare"]["validation"],
                "test": report["fare"]["test"],
            },
            "demand": {
                "train_rows": report["demand"]["train_rows"],
                "zones": report["demand"]["zones"],
                "features": report["demand"]["features"],
                "validation": report["demand"]["validation"],
                "test": report["demand"]["test"],
            },
            "prediction_range": {
                "first_hour": results.first_hour.isoformat(),
                "last_hour": results.last_hour.isoformat(),
            },
        }

    @app.get("/fullspan/zones")
    def zones():
        return [results.zone(zone_id) for zone_id in results.zone_ids]

    @app.get("/fullspan/demand/forecast")
    def demand_forecast(
        zone_id: int = Query(gt=0),
        target_hour: datetime = Query(description="YYYY-MM-DDTHH:00:00, January-February 2024"),
    ):
        if target_hour.minute or target_hour.second or target_hour.microsecond or target_hour.tzinfo:
            raise HTTPException(422, "target_hour must be on the hour, with no timezone")
        position = results.index.get((zone_id, target_hour))
        if position is None:
            raise HTTPException(404, "No held-out prediction for that zone and hour")
        row = results.row(position)
        return {
            **results.zone(zone_id),
            **row,
            "served_model": SERVED_DEMAND_MODEL.removesuffix("_pred"),
            "served_prediction": row["predictions"][SERVED_DEMAND_MODEL.removesuffix("_pred")],
        }

    @app.get("/fullspan/demand/day")
    def demand_day(zone_id: int = Query(gt=0), day: date = Query(description="YYYY-MM-DD")):
        positions = results.days.get((zone_id, day))
        if not positions:
            raise HTTPException(404, "No held-out predictions for that zone and day")
        rows = [results.row(position) for position in positions]
        day_mae = {
            name: sum(abs(r["actual_pickups"] - r["predictions"][name]) for r in rows) / len(rows)
            for name in rows[0]["predictions"]
        }
        return {**results.zone(zone_id), "day": day.isoformat(), "hours": rows, "day_mae": day_mae}

    @app.post("/fullspan/fare/estimate")
    def fare_estimate(request: FareEstimateRequest):
        for zone_id in (request.pickup_zone_id, request.dropoff_zone_id):
            if zone_id not in results.zone_names:
                raise HTTPException(422, f"Unknown TLC zone {zone_id}")
        median = results.route_medians.get((request.pickup_zone_id, request.dropoff_zone_id))
        return {
            "pickup": results.zone(request.pickup_zone_id),
            "dropoff": results.zone(request.dropoff_zone_id),
            "estimated_fare_usd": median if median is not None else results.overall_fare,
            "currency": "USD",
            "estimator": "route_median_trained_on_2023",
            "used_overall_median": median is None,
        }

    return app


def load_app() -> FastAPI:
    artifacts = Path(os.getenv(ARTIFACTS_ENV) or DEFAULT_ARTIFACTS)
    zone_lookup = Path(os.getenv(LOOKUP_ENV) or DEFAULT_ZONE_LOOKUP)
    return create_app(FullspanResults(artifacts, zone_lookup))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    args = parser.parse_args(argv)
    uvicorn.run(load_app(), host=args.host, port=args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
