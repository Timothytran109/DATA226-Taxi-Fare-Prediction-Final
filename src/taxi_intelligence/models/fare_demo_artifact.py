"""Generate the fare-serving demo artifact from a locally cleaned January batch.

This produces ``artifacts/fare-serving/january-2024/route-medians.json`` in the
exact schema the combined API expects (`serving/routes/fare.py`), computed from
your own freshly-cleaned January ``accepted`` batch — so the fare half of the
demo runs without the verified bundle.

It uses only Spark SQL (``percentile_approx``), so it needs no NumPy/MLlib and
runs in the plain pipeline image:

    docker compose run --rm -T -v ./src:/app/task-src:ro -e PYTHONPATH=/app/task-src \
      pipeline python -m taxi_intelligence.models.fare_demo_artifact
"""

from __future__ import annotations

import argparse
import glob
import json
from datetime import datetime
from pathlib import Path

from pyspark.sql import functions as F

from taxi_intelligence.ingestion.inspect import create_spark_session
from taxi_intelligence.processing.zones import read_lookup

# The API pins the fare training window to Jan 1–21 2024 inclusive.
TRAIN_START = datetime(2024, 1, 1)
TRAIN_END = datetime(2024, 1, 22)  # exclusive
MEDIAN_METHOD = "Spark percentile_approx (approximate)"
MEDIAN_ACCURACY = 1000
DEFAULT_OUTPUT = Path("artifacts/fare-serving/january-2024/route-medians.json")
ACCEPTED_GLOB = "processed/yellow/year=2024/month=01/*/batch=*/accepted"
ZONE_LOOKUP = Path("data/reference/taxi_zones/taxi_zone_lookup.csv")
ZONE_CONTRACT = Path("configs/contracts/yellow-january-v1.json")


def _in_train_window(column):
    return (column >= F.lit(TRAIN_START.strftime("%Y-%m-%d %H:%M:%S")).cast("timestamp_ntz")) & (
        column < F.lit(TRAIN_END.strftime("%Y-%m-%d %H:%M:%S")).cast("timestamp_ntz")
    )


def run(data_root: Path, output_path: Path) -> dict:
    root = data_root.resolve()
    accepted_paths = sorted(glob.glob(str(root / ACCEPTED_GLOB)))
    if not accepted_paths:
        raise FileNotFoundError(
            f"No cleaned January 'accepted' batch under {root / 'processed/yellow'}. "
            "Run the January batch job first."
        )

    # Same zone identity the API will verify against. The contract lives at the
    # repo root (the parent of the data root, e.g. /app/configs for /app/data).
    repo_root = root.parent
    contract_path = repo_root / ZONE_CONTRACT
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    lookup_path = root / "reference/taxi_zones/taxi_zone_lookup.csv"
    rows, zone_facts = read_lookup(lookup_path, contract)
    geographic_ids = sorted(r["LocationID"] for r in rows if r["geographic"])

    spark = create_spark_session("fare-demo-artifact")
    try:
        spark.sparkContext.setLogLevel("WARN")
        spark.conf.set("spark.sql.shuffle.partitions", "16")

        accepted = spark.read.parquet(*accepted_paths)
        fare = F.col("fare_amount").cast("double")
        eligible = accepted.where(
            F.coalesce(F.col("DOLocationID").isin(*geographic_ids), F.lit(False))
            & _in_train_window(F.col("tpep_pickup_datetime"))
            & fare.isNotNull()
            & ~F.isnan(fare)
            & (fare > 0)
        ).select(
            F.col("PULocationID").cast("int").alias("pu"),
            F.col("DOLocationID").cast("int").alias("do"),
            fare.alias("fare_amount"),
        )

        route_rows = (
            eligible.groupBy("pu", "do")
            .agg(F.percentile_approx("fare_amount", 0.5, MEDIAN_ACCURACY).alias("median"))
            .collect()
        )
        overall = eligible.agg(
            F.percentile_approx("fare_amount", 0.5, MEDIAN_ACCURACY).alias("m")
        ).first()["m"]

        route_medians: dict[str, dict[str, float]] = {}
        count = 0
        for row in route_rows:
            if row["median"] is None or float(row["median"]) <= 0:
                continue
            route_medians.setdefault(str(row["pu"]), {})[str(row["do"])] = float(row["median"])
            count += 1

        artifact = {
            "artifact_version": 1,
            "estimator": "route_median",
            "target": "fare_amount",
            "currency": "USD",
            "median_method": MEDIAN_METHOD,
            "median_accuracy": MEDIAN_ACCURACY,
            "training": {
                "pickup_time_start_inclusive": "2024-01-01",
                "pickup_time_end_exclusive": "2024-01-22",
            },
            "source": {
                "zone_lookup_sha256": zone_facts["sha256"],
                "accepted_batches": [Path(p).parent.name for p in accepted_paths],
            },
            "overall_training_median_usd": float(overall),
            "route_count": count,
            "route_medians_usd": route_medians,
        }

        out = output_path if output_path.is_absolute() else root.parent / output_path
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(artifact, indent=2) + "\n", encoding="utf-8")
        return {"output": str(out), "route_count": count, "overall_median_usd": float(overall)}
    finally:
        spark.stop()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, default=Path("/app/data"))
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    print(json.dumps(run(args.data_root, args.output), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
