"""Evaluate a January 2024 route-median fare baseline."""

import argparse
import hashlib
import json
import logging
from datetime import datetime
from pathlib import Path

from pyspark import StorageLevel
from pyspark.sql import DataFrame
from pyspark.sql import functions as F
from pyspark.sql.types import IntegralType, NumericType, TimestampNTZType

from taxi_intelligence.ingestion.inspect import create_spark_session
from taxi_intelligence.processing.batch import inventory
from taxi_intelligence.processing.zones import read_lookup

PINNED_BATCH = Path(
    "processed/yellow/year=2024/month=01/v1/batch=8e64286012e892812aeae741"
)
PINNED_REPORT = PINNED_BATCH / "report.json"
OUTPUT_REPORT = Path("demand/yellow/year=2024/month=01/v1/fare-baseline/report.json")
CONFIG_ROOT = Path("/app/configs")
CONTRACT_PATH = CONFIG_ROOT / "contracts/yellow-january-v1.json"
ZONE_MANIFEST_PATH = CONFIG_ROOT / "source-manifests/taxi-zones.json"
ZONE_LOOKUP = Path("reference/taxi_zones/taxi_zone_lookup.csv")
START = datetime(2024, 1, 1)
END = datetime(2024, 2, 1)
SPLITS = {
    "train": (START, datetime(2024, 1, 22)),
    "validation": (datetime(2024, 1, 22), datetime(2024, 1, 25)),
    "test": (datetime(2024, 1, 25), END),
}
MEDIAN_ACCURACY = 1000


def sha256_file(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def require_file(path: Path) -> None:
    if not path.is_file():
        raise FileNotFoundError(f"Required fare baseline input missing: {path}")


def load_january_input(spark, data_root: Path):
    root = data_root.resolve()
    report_path = root / PINNED_REPORT
    batch_folder = root / PINNED_BATCH
    accepted_path = batch_folder / "accepted"
    lookup_path = root / ZONE_LOOKUP
    zone_receipt_path = lookup_path.with_name(lookup_path.name + ".receipt.json")
    if not accepted_path.is_dir():
        raise FileNotFoundError(
            f"Required fare baseline input missing: {accepted_path}"
        )
    for path in (
        report_path,
        lookup_path,
        zone_receipt_path,
        CONTRACT_PATH,
        ZONE_MANIFEST_PATH,
    ):
        require_file(path)

    report = json.loads(report_path.read_text(encoding="utf-8"))
    identity = report.get("identity", {})
    identity_key = hashlib.sha256(
        json.dumps(identity, sort_keys=True).encode("utf-8")
    ).hexdigest()[:24]
    if (
        report.get("report_version") != 1
        or report.get("output_relative_path") != PINNED_BATCH.as_posix()
        or batch_folder.name != f"batch={identity_key}"
        or report_path.parent != batch_folder
    ):
        raise ValueError("Pinned January fare input report path/identity mismatch")

    required_checks = (
        "count_reconciliation",
        "source_multiset_preserved_both_directions",
        "annotations_recomputed_and_matched",
        "eligibility_and_reasons_checked",
        "raw_and_receipt_unchanged",
    )
    if (
        not all(
            report.get("validation", {}).get(name) is True for name in required_checks
        )
        or report["counts"]["accepted"] + report["counts"]["quarantined"]
        != report["counts"]["input"]
        or inventory(batch_folder) != report["inventory"]
    ):
        raise ValueError("Pinned January validation report/inventory did not verify")

    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    manifest = json.loads(ZONE_MANIFEST_PATH.read_text(encoding="utf-8"))
    zone_receipt = json.loads(zone_receipt_path.read_text(encoding="utf-8"))
    zone_rows, zone_facts = read_lookup(lookup_path, contract)
    if (
        zone_receipt.get("source") != manifest
        or zone_receipt.get("facts") != zone_facts
        or report["lookup"]["receipt"] != zone_receipt
        or report["lookup"]["facts"] != zone_facts
        or identity.get("lookup_sha256") != zone_facts["sha256"]
        or identity.get("lookup_receipt_sha256") != sha256_file(zone_receipt_path)
    ):
        raise ValueError("Pinned TLC zone lookup does not match the batch report")

    accepted = spark.read.parquet(str(accepted_path))
    if accepted.schema.jsonValue() != report["output_schema"]:
        raise ValueError("Accepted January Parquet schema differs from its report")
    geographic_zone_ids = [row["LocationID"] for row in zone_rows if row["geographic"]]
    return accepted, geographic_zone_ids, report, zone_facts


def split_condition(pickup_column, split_name: str):
    start, end = SPLITS[split_name]
    return (pickup_column >= F.lit(start).cast("timestamp_ntz")) & (
        pickup_column < F.lit(end).cast("timestamp_ntz")
    )


def prepare_eligible_january_rows(
    accepted: DataFrame,
    geographic_zone_ids: list[int],
    expected_input_rows: int | None = None,
) -> tuple[DataFrame, dict]:
    required_columns = {
        "tpep_pickup_datetime",
        "PULocationID",
        "DOLocationID",
        "fare_amount",
    }
    if not required_columns.issubset(accepted.columns):
        raise ValueError(
            f"Accepted Parquet is missing required columns: "
            f"{sorted(required_columns - set(accepted.columns))}"
        )
    if (
        not isinstance(
            accepted.schema["tpep_pickup_datetime"].dataType, TimestampNTZType
        )
        or not isinstance(accepted.schema["PULocationID"].dataType, IntegralType)
        or not isinstance(accepted.schema["DOLocationID"].dataType, IntegralType)
        or not isinstance(accepted.schema["fare_amount"].dataType, NumericType)
    ):
        raise ValueError(
            "Fare baseline input has unexpected pickup, zone, or fare types"
        )
    if not geographic_zone_ids or len(geographic_zone_ids) != len(
        set(geographic_zone_ids)
    ):
        raise ValueError("Pinned geographic taxi-zone IDs must be unique and nonempty")

    prepared = accepted.select(
        F.col("tpep_pickup_datetime").alias("pickup_time"),
        F.col("PULocationID").cast("int").alias("pickup_zone_id"),
        F.col("DOLocationID").cast("int").alias("dropoff_zone_id"),
        F.col("fare_amount").cast("double").alias("fare_amount"),
    )
    fare = F.col("fare_amount")
    dropoff_geographic = F.coalesce(
        F.col("dropoff_zone_id").isin(*geographic_zone_ids), F.lit(False)
    )
    invalid_fare = (
        fare.isNull()
        | F.isnan(fare)
        | (F.abs(fare) == F.lit(float("inf")))
        | (fare <= 0)
    )
    prepared = prepared.withColumn(
        "_dropoff_geographic", dropoff_geographic
    ).withColumn("_invalid_fare", invalid_fare)
    pickup = F.col("pickup_time")
    in_january = (pickup >= F.lit(START).cast("timestamp_ntz")) & (
        pickup < F.lit(END).cast("timestamp_ntz")
    )
    eligibility = (
        prepared.agg(
            F.count("*").alias("input_rows"),
            F.count(F.when(~F.col("_dropoff_geographic"), 1)).alias(
                "dropoff_not_geographic_rows"
            ),
            F.count(F.when(F.col("_invalid_fare"), 1)).alias(
                "fare_not_finite_positive_rows"
            ),
            F.count(
                F.when(
                    ~F.col("_dropoff_geographic") & F.col("_invalid_fare"),
                    1,
                )
            ).alias("both_rules_rows"),
            F.count(F.when(pickup.isNull() | ~in_january, 1)).alias(
                "pickup_outside_january_rows"
            ),
        )
        .first()
        .asDict()
    )
    if (
        expected_input_rows is not None
        and eligibility["input_rows"] != expected_input_rows
    ):
        raise ValueError(
            "Accepted row count differs from the January report: "
            f"{eligibility['input_rows']} != {expected_input_rows}"
        )
    if eligibility["pickup_outside_january_rows"]:
        raise ValueError("Accepted January input contains pickups outside January")

    eligibility["excluded_rows"] = (
        eligibility["dropoff_not_geographic_rows"]
        + eligibility["fare_not_finite_positive_rows"]
        - eligibility["both_rules_rows"]
    )
    eligibility["eligible_rows"] = (
        eligibility["input_rows"] - eligibility["excluded_rows"]
    )
    if (
        eligibility["eligible_rows"] + eligibility["excluded_rows"]
        != eligibility["input_rows"]
    ):
        raise ValueError("Fare eligibility counts do not reconcile to input rows")
    eligible = prepared.where(
        F.col("_dropoff_geographic") & ~F.col("_invalid_fare")
    ).select("pickup_time", "pickup_zone_id", "dropoff_zone_id", "fare_amount")
    return eligible, eligibility


def calculate_training_medians(training: DataFrame) -> tuple[DataFrame, float]:
    route_medians = training.groupBy("pickup_zone_id", "dropoff_zone_id").agg(
        F.percentile_approx(
            "fare_amount",
            0.5,
            MEDIAN_ACCURACY,
        ).alias("route_median_usd")
    )
    overall_median = training.agg(
        F.percentile_approx(
            "fare_amount",
            0.5,
            MEDIAN_ACCURACY,
        ).alias("overall_median_usd")
    ).first()["overall_median_usd"]
    if overall_median is None:
        raise ValueError("January fare training median is unavailable")
    return route_medians, float(overall_median)


def score_split(
    evaluation: DataFrame,
    route_medians: DataFrame,
    overall_median: float,
) -> dict:
    input_rows = evaluation.count()
    joined = evaluation.join(
        route_medians,
        ["pickup_zone_id", "dropoff_zone_id"],
        "left",
    )
    route_median = F.col("route_median_usd")
    fallback = route_median.isNull()
    scored = joined.withColumn(
        "predicted_fare_usd",
        F.coalesce(route_median, F.lit(overall_median)),
    ).withColumn("used_fallback", fallback)
    totals = (
        scored.agg(
            F.count("*").alias("scored_rows"),
            F.count(F.when(F.col("used_fallback"), 1)).alias("fallback_rows"),
            F.avg(F.abs(F.col("fare_amount") - F.col("predicted_fare_usd"))).alias(
                "mae_usd"
            ),
        )
        .first()
        .asDict()
    )
    if totals["scored_rows"] != input_rows:
        raise ValueError(
            "Route-median join changed evaluation row count: "
            f"{input_rows} input, {totals['scored_rows']} scored"
        )
    return {
        "input_rows": input_rows,
        "scored_rows": totals["scored_rows"],
        "row_count_preserved": True,
        "mae_usd": float(totals["mae_usd"]) if totals["mae_usd"] is not None else None,
        "fallback_rows": totals["fallback_rows"],
        "fallback_rate": (
            totals["fallback_rows"] / totals["scored_rows"]
            if totals["scored_rows"]
            else None
        ),
    }


def evaluate_january_fare_baseline(
    accepted: DataFrame,
    geographic_zone_ids: list[int],
    expected_input_rows: int | None = None,
) -> dict:
    eligible, eligibility = prepare_eligible_january_rows(
        accepted,
        geographic_zone_ids,
        expected_input_rows,
    )
    eligible = eligible.persist(StorageLevel.DISK_ONLY)
    route_medians = None
    try:
        split_frames = {
            name: eligible.where(split_condition(F.col("pickup_time"), name))
            for name in SPLITS
        }
        split_rows = {name: frame.count() for name, frame in split_frames.items()}
        if sum(split_rows.values()) != eligibility["eligible_rows"]:
            raise ValueError("Eligible January rows did not reconcile across splits")
        training = split_frames["train"]
        training_rows = split_rows["train"]
        if not training_rows:
            raise ValueError("January fare training split is empty")
        route_medians, overall_median = calculate_training_medians(training)
        route_medians = route_medians.persist(StorageLevel.DISK_ONLY)

        evaluation = {
            name: score_split(split_frames[name], route_medians, overall_median)
            for name in ("validation", "test")
        }
        return {
            "requested_time_proxy": (
                "Recorded tpep_pickup_datetime; used only for the chronological split, "
                "not as a baseline feature."
            ),
            "eligibility": eligibility,
            "split_rows": split_rows,
            "medians": {
                "method": "Spark percentile_approx (approximate)",
                "accuracy": MEDIAN_ACCURACY,
                "route_count": route_medians.count(),
                "training_rows": training_rows,
                "overall_training_median_usd": float(overall_median),
            },
            "evaluation": evaluation,
        }
    finally:
        if route_medians is not None:
            route_medians.unpersist()
        eligible.unpersist()


def run(data_root: Path = Path("/app/data")) -> dict:
    root = data_root.resolve()
    spark = create_spark_session("january-fare-baseline")
    try:
        spark.sparkContext.setLogLevel("WARN")
        spark.conf.set("spark.sql.shuffle.partitions", "8")
        accepted, geographic_zone_ids, source_report, zone_facts = load_january_input(
            spark,
            root,
        )
        result = evaluate_january_fare_baseline(
            accepted,
            geographic_zone_ids,
            expected_input_rows=source_report["counts"]["accepted"],
        )
        result["input"] = {
            "batch_report": PINNED_REPORT.as_posix(),
            "accepted_parquet": (PINNED_BATCH / "accepted").as_posix(),
            "validation_run_id": source_report["run_id"],
            "accepted_rows": source_report["counts"]["accepted"],
            "zone_lookup": ZONE_LOOKUP.as_posix(),
            "zone_lookup_sha256": zone_facts["sha256"],
            "geographic_zone_count": zone_facts["geographic_rows"],
        }
        result["output_report"] = OUTPUT_REPORT.as_posix()
        output_path = root / OUTPUT_REPORT
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(
            json.dumps(result, indent=2, allow_nan=False) + "\n",
            encoding="utf-8",
        )
        return result
    finally:
        spark.stop()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, default=Path("/app/data"))
    args = parser.parse_args()
    try:
        print(json.dumps(run(args.data_root), indent=2, allow_nan=False))
    except Exception:
        logging.exception("January fare baseline failed")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
