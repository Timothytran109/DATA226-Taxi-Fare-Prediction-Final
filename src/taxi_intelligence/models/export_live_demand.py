"""Export the trained demand linear regression for live prediction in the API.

Reads the Spark pipeline saved by ``fullspan_train.py`` and writes
``<output>/demand/live-model.json`` with:

* the model's intercept and 33 weights (4 numeric inputs + one-hot hour/day),
* the 2023 zone-hour profile (``zone_hour_mean``) built exactly as in training,
* recorded zone-hour pickups from 2023-12-25 through 2024-02-29, so the API can
  look up the last hour / same hour yesterday / same hour last week itself.

Before writing, every saved Spark batch prediction (January and February 2024)
is recomputed with ``serving.live_demand`` -- the code the API runs -- and the
largest difference is recorded. Run after ``fullspan_train`` (reuses its
cleaned trips; no retraining)::

    docker compose run --rm -T -v ./src:/app/task-src:ro -e PYTHONPATH=/app/task-src pipeline \
      sh -c "<numpy install as for fullspan_train> && python -m taxi_intelligence.models.export_live_demand"
"""

from __future__ import annotations

import argparse
import json
import time
from datetime import timedelta
from pathlib import Path

import pyarrow.parquet as pq
from pyspark.ml import PipelineModel
from pyspark.sql import functions as F

from taxi_intelligence.models.fullspan_train import (
    CLEAN_DIR,
    DEFAULT_OUTPUT,
    TEST,
    TRAIN,
    VALIDATION,
    ZONE_CONTRACT,
    ZONE_LOOKUP,
    build_zone_hour_grid,
    epoch_hour,
    spark_session,
)
from taxi_intelligence.processing.zones import read_lookup
from taxi_intelligence.serving.live_demand import LAGS, LiveDemandModel, hour_index

HISTORY_START = VALIDATION[0] - timedelta(hours=max(LAGS.values()))
NUMERIC = ["lag_1h", "lag_24h", "lag_168h", "zone_hour_mean"]
PARITY_TOLERANCE = 1e-6


def model_weights(model_dir: Path) -> dict:
    encoder, assembler, regression = PipelineModel.load(str(model_dir)).stages
    hour_size, day_size = encoder.categorySizes
    if encoder.getInputCols() != ["hour_of_day", "day_of_week"] or not encoder.getDropLast():
        raise ValueError("Unexpected one-hot encoder layout")
    if assembler.getInputCols() != [*NUMERIC, "hour_vec", "dow_vec"]:
        raise ValueError(f"Unexpected feature order: {assembler.getInputCols()}")
    coefficients = [float(c) for c in regression.coefficients]
    if len(coefficients) != len(NUMERIC) + (hour_size - 1) + (day_size - 1):
        raise ValueError("Coefficient count does not match the feature layout")
    hours_end = len(NUMERIC) + hour_size - 1
    return {
        "intercept": float(regression.intercept),
        "numeric_weights": dict(zip(NUMERIC, coefficients[: len(NUMERIC)], strict=True)),
        "hour_of_day_weights": coefficients[len(NUMERIC) : hours_end],
        "day_of_week_weights": coefficients[hours_end:],
    }


def parity(live: LiveDemandModel, predictions_dir: Path) -> dict:
    table = pq.read_table(predictions_dir, columns=["zone_id", "target_hour", "linear_regression_pred"]).to_pydict()
    worst, rows = 0.0, 0
    for zone_id, target, expected in zip(*table.values(), strict=True):
        index = hour_index(target)
        inputs = live.inputs(int(zone_id), index)
        predicted, _, _ = live.predict(inputs["values"], inputs["hour_of_day"], inputs["day_of_week"])
        worst = max(worst, abs(predicted - expected))
        rows += 1
    return {"rows": rows, "max_abs_diff": worst, "checked_against": "demand/predictions (Spark batch, Jan-Feb 2024)"}


def run(data_root: Path, output: Path) -> dict:
    started = time.time()
    root = data_root.resolve()
    output = output if output.is_absolute() else root.parent / output
    contract = json.loads((root.parent / ZONE_CONTRACT).read_text(encoding="utf-8"))
    rows, _ = read_lookup(root / ZONE_LOOKUP, contract)
    geo_ids = sorted(r["LocationID"] for r in rows if r["geographic"])
    clean_dir = root / CLEAN_DIR
    months = sorted(p.name.split("=", 1)[1] for p in clean_dir.glob("source_month=*"))
    if not (clean_dir / "_SUCCESS").is_file() or not months:
        raise FileNotFoundError(f"Run fullspan_train first: no cleaned trips at {clean_dir}")

    spark = spark_session("export-live-demand")
    try:
        spark.sparkContext.setLogLevel("WARN")
        accepted = spark.read.parquet(str(clean_dir)).where(F.col("rejection").isNull())
        grid = build_zone_hour_grid(spark, accepted, geo_ids, months).persist()

        # Same rows and averaging as train_demand: training hours with a full week of history.
        train_rows = grid.where(F.col("lag_168h").isNotNull()).where(
            (F.col("hour_idx") >= epoch_hour(TRAIN[0])) & (F.col("hour_idx") < epoch_hour(TRAIN[1]))
        )
        profile = {zone: [0.0] * 24 for zone in geo_ids}
        for row in train_rows.groupBy("zone_id", "hour_of_day").agg(F.avg("pickups").alias("mean")).collect():
            profile[row["zone_id"]][row["hour_of_day"]] = float(row["mean"])

        first, end = epoch_hour(HISTORY_START), epoch_hour(TEST[1])
        counts = {zone: [0] * (end - first) for zone in geo_ids}
        history_rows = grid.where((F.col("hour_idx") >= first) & (F.col("hour_idx") < end))
        for row in history_rows.select("zone_id", "hour_idx", "pickups").collect():
            counts[row["zone_id"]][row["hour_idx"] - first] = int(row["pickups"])

        spec = {
            "artifact_version": 1,
            "model": "Spark MLlib LinearRegression - next-hour pickups per zone",
            "source_model": "demand/linear-regression-model",
            "trained_on": f"{TRAIN[0]:%Y-%m-%d} to {TRAIN[1]:%Y-%m-%d} (all of 2023)",
            **model_weights(output / "demand" / "linear-regression-model"),
            "zone_hour_mean": {str(zone): values for zone, values in profile.items()},
            "history": {
                "first_hour": HISTORY_START.isoformat(),
                "hours": end - first,
                "counts": {str(zone): values for zone, values in counts.items()},
            },
        }
    finally:
        spark.stop()

    spec["parity"] = parity(LiveDemandModel(spec), output / "demand" / "predictions")
    if spec["parity"]["max_abs_diff"] > PARITY_TOLERANCE:
        raise ValueError(f"Live predictions differ from Spark: {spec['parity']}")
    target = output / "demand" / "live-model.json"
    target.write_text(json.dumps(spec, separators=(",", ":")), encoding="utf-8")
    return {"path": str(target), "parity": spec["parity"], "seconds": round(time.time() - started, 1)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data-root", type=Path, default=Path("/app/data"))
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    print(json.dumps(run(args.data_root, args.output), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
