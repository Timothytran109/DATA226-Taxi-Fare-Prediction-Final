"""Export the January route-median fare estimator for serving."""

import argparse
import json
import logging
import math
from pathlib import Path

from pyspark import StorageLevel
from pyspark.sql import functions as F

from taxi_intelligence.ingestion.inspect import create_spark_session
from taxi_intelligence.models import fare_baseline

DEFAULT_ARTIFACT_PATH = Path(
    "/app/artifacts/fare-serving/january-2024/route-medians.json"
)


def estimate_from_export(
    artifact: dict,
    pickup_zone_id: int,
    dropoff_zone_id: int,
) -> float:
    pickup_key = str(int(pickup_zone_id))
    dropoff_key = str(int(dropoff_zone_id))
    route_median = artifact["route_medians_usd"].get(pickup_key, {}).get(dropoff_key)
    if route_median is None:
        return float(artifact["overall_training_median_usd"])
    return float(route_median)


def _route_medians_as_json(route_medians) -> dict:
    routes = {}
    for row in route_medians.orderBy(
        "pickup_zone_id", "dropoff_zone_id"
    ).toLocalIterator():
        pickup_key = str(row["pickup_zone_id"])
        dropoff_key = str(row["dropoff_zone_id"])
        median = float(row["route_median_usd"])
        if not math.isfinite(median):
            raise ValueError("Route median must be finite")
        pickup_routes = routes.setdefault(pickup_key, {})
        if dropoff_key in pickup_routes:
            raise ValueError("Duplicate route median encountered")
        pickup_routes[dropoff_key] = median
    return routes


def _find_unseen_geographic_route(
    geographic_zone_ids: list[int],
    route_medians_usd: dict,
) -> tuple[int, int]:
    for pickup_zone_id in geographic_zone_ids:
        pickup_routes = route_medians_usd.get(str(pickup_zone_id), {})
        for dropoff_zone_id in geographic_zone_ids:
            if str(dropoff_zone_id) not in pickup_routes:
                return pickup_zone_id, dropoff_zone_id
    raise ValueError("No unseen geographic route is available for fallback check")


def _verify_export(
    artifact_path: Path,
    route_medians,
    overall_training_median: float,
    geographic_zone_ids: list[int],
) -> dict:
    artifact = json.loads(artifact_path.read_text(encoding="utf-8"))
    exported_routes = artifact["route_medians_usd"]
    exported_route_count = sum(len(routes) for routes in exported_routes.values())
    if exported_route_count != artifact["route_count"]:
        raise ValueError("Exported route count does not match route entries")
    if not math.isclose(
        float(artifact["overall_training_median_usd"]),
        overall_training_median,
        rel_tol=0.0,
        abs_tol=0.0,
    ):
        raise ValueError("Exported overall median differs from the baseline")

    known = route_medians.orderBy("pickup_zone_id", "dropoff_zone_id").first()
    if known is None:
        raise ValueError("No route medians were produced")
    pickup_zone_id = int(known["pickup_zone_id"])
    dropoff_zone_id = int(known["dropoff_zone_id"])
    known_baseline_median = float(
        route_medians.where(
            (F.col("pickup_zone_id") == pickup_zone_id)
            & (F.col("dropoff_zone_id") == dropoff_zone_id)
        )
        .select("route_median_usd")
        .first()["route_median_usd"]
    )
    known_export_median = estimate_from_export(
        artifact, pickup_zone_id, dropoff_zone_id
    )
    if known_export_median != known_baseline_median:
        raise ValueError("Known route median differs from the baseline calculation")

    unseen_pickup, unseen_dropoff = _find_unseen_geographic_route(
        geographic_zone_ids,
        exported_routes,
    )
    unseen_prediction = estimate_from_export(artifact, unseen_pickup, unseen_dropoff)
    if unseen_prediction != overall_training_median:
        raise ValueError("Unseen route did not fall back to the overall median")
    return {
        "route_count": exported_route_count,
        "known_route": {
            "pickup_zone_id": pickup_zone_id,
            "dropoff_zone_id": dropoff_zone_id,
            "baseline_median_usd": known_baseline_median,
            "exported_median_usd": known_export_median,
            "matches_baseline": True,
        },
        "unseen_route": {
            "pickup_zone_id": unseen_pickup,
            "dropoff_zone_id": unseen_dropoff,
            "prediction_usd": unseen_prediction,
            "overall_training_median_usd": overall_training_median,
            "uses_overall_fallback": True,
        },
    }


def run(
    data_root: Path = Path("/app/data"),
    artifact_path: Path = DEFAULT_ARTIFACT_PATH,
) -> dict:
    root = data_root.resolve()
    output_path = artifact_path.resolve()
    spark = create_spark_session("january-fare-serving-export")
    eligible = None
    route_medians = None
    try:
        spark.sparkContext.setLogLevel("WARN")
        spark.conf.set("spark.sql.shuffle.partitions", "8")
        accepted, geographic_zone_ids, source_report, zone_facts = (
            fare_baseline.load_january_input(spark, root)
        )
        eligible, eligibility = fare_baseline.prepare_eligible_january_rows(
            accepted,
            geographic_zone_ids,
            expected_input_rows=source_report["counts"]["accepted"],
        )
        eligible = eligible.persist(StorageLevel.DISK_ONLY)
        splits = {
            name: eligible.where(
                fare_baseline.split_condition(F.col("pickup_time"), name)
            )
            for name in fare_baseline.SPLITS
        }
        split_rows = {name: split.count() for name, split in splits.items()}
        if sum(split_rows.values()) != eligibility["eligible_rows"]:
            raise ValueError("Eligible January rows did not reconcile across splits")
        training = splits["train"]
        if not split_rows["train"]:
            raise ValueError("January fare training split is empty")
        route_medians, overall_median = fare_baseline.calculate_training_medians(
            training
        )
        route_medians = route_medians.persist(StorageLevel.DISK_ONLY)
        route_count = route_medians.count()
        if not route_count:
            raise ValueError("January fare route medians are unavailable")
        route_map = _route_medians_as_json(route_medians)
        if sum(len(routes) for routes in route_map.values()) != route_count:
            raise ValueError("Serialized route medians do not match Spark route count")

        train_start, train_end = fare_baseline.SPLITS["train"]
        artifact = {
            "artifact_version": 1,
            "estimator": "route_median",
            "target": "fare_amount",
            "currency": "USD",
            "median_method": "Spark percentile_approx (approximate)",
            "median_accuracy": fare_baseline.MEDIAN_ACCURACY,
            "source": {
                "batch_path": fare_baseline.PINNED_BATCH.as_posix(),
                "batch_report_path": fare_baseline.PINNED_REPORT.as_posix(),
                "accepted_parquet_path": (
                    fare_baseline.PINNED_BATCH / "accepted"
                ).as_posix(),
                "validation_run_id": source_report["run_id"],
                "accepted_rows": source_report["counts"]["accepted"],
                "zone_lookup_path": fare_baseline.ZONE_LOOKUP.as_posix(),
                "zone_lookup_sha256": zone_facts["sha256"],
            },
            "training": {
                "pickup_time_start_inclusive": train_start.date().isoformat(),
                "pickup_time_end_exclusive": train_end.date().isoformat(),
                "eligible_rows": split_rows["train"],
            },
            "overall_training_median_usd": overall_median,
            "route_count": route_count,
            "route_medians_usd": route_map,
        }
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(
            json.dumps(artifact, indent=2, allow_nan=False, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        checks = _verify_export(
            output_path,
            route_medians,
            overall_median,
            geographic_zone_ids,
        )
        return {
            "artifact_path": str(output_path),
            "input_batch": fare_baseline.PINNED_BATCH.as_posix(),
            "training_rows": split_rows["train"],
            "overall_training_median_usd": overall_median,
            "route_count": route_count,
            "checks": checks,
        }
    finally:
        if route_medians is not None:
            route_medians.unpersist()
        if eligible is not None:
            eligible.unpersist()
        spark.stop()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, default=Path("/app/data"))
    parser.add_argument("--artifact-path", type=Path, default=DEFAULT_ARTIFACT_PATH)
    args = parser.parse_args()
    try:
        print(json.dumps(run(args.data_root, args.artifact_path), indent=2))
    except Exception:
        logging.exception("January fare serving export failed")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
