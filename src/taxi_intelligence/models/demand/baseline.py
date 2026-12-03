"""Evaluate the January 2024 same-zone, same-hour-last-week demand baseline."""

import argparse
import json
import logging
import os
import tempfile
from datetime import UTC, datetime
from pathlib import Path

import pyspark
from pyspark.sql import functions as F

from taxi_intelligence.features import zone_hourly
from taxi_intelligence.ingestion.acquire import publish_no_replace
from taxi_intelligence.ingestion.inspect import create_spark_session
from taxi_intelligence.processing.batch import sha
from taxi_intelligence.experiments import mlflow_logging

INPUT_BATCH = zone_hourly.OUTPUT_ROOT / "batch=9bc0ed5ba9b5a4ef22f127ad"
INPUT_REPORT_SHA = "b11e974a97eeb3860b97b88ba699d0b6d89a85f049e865f4a3edb76f46273f00"
OUTPUT_ROOT = Path("demand/baseline/yellow/year=2024/month=01/v1")
SPLITS = {
    "train": (datetime(2024, 1, 1), datetime(2024, 1, 22)),
    "validation": (datetime(2024, 1, 22), datetime(2024, 1, 25)),
    "test": (datetime(2024, 1, 25), datetime(2024, 2, 1)),
}
KEY = ["zone_id", "pickup_hour"]
# Checked in this order; each excluded target row gets exactly one reason.
EXCLUSIONS = (
    "target_unavailable",
    "lag_before_input",
    "lag_absent",
    "lag_uncovered",
    "lag_unavailable",
)
PREDICTION_SCHEMA = [
    ("split", "string"),
    ("zone_id", "int"),
    ("target_hour", "timestamp_ntz"),
    ("lag_hour", "timestamp_ntz"),
    ("predicted_pickup_count", "bigint"),
    ("actual_pickup_count", "bigint"),
]
AVAILABILITY = (
    "Assumed: a covered historical count from exactly seven days before the target "
    "hour is available by the forecast issue time (the start of the target hour). "
    "The TLC input has no arrival timestamps, so this is not verified."
)


def _require_unique(frame, label):
    if frame.groupBy(*KEY).count().where("count > 1").limit(1).count():
        raise ValueError(f"Duplicate zone-hour keys in {label}")


def _ntz(value):
    # A string literal keeps the clock value under any Spark session time zone.
    return F.lit(value.isoformat()).cast("timestamp_ntz")


def join_weekly_lag(targets, history, input_start):
    """Return one row per target with its t-7d prediction or exclusion reason.

    A prediction depends only on the history row. exclusion_reason also covers
    a target without a covered count, which cannot be scored.
    """
    _require_unique(targets, "targets")
    _require_unique(history, "history")
    lagged = targets.select(
        "zone_id",
        "pickup_hour",
        F.col("pickup_count").alias("actual"),
        F.col("coverage_status").alias("target_status"),
        (F.col("pickup_hour") - F.expr("INTERVAL '7' DAY")).alias("lag_hour"),
    )
    source = history.select(
        "zone_id",
        F.col("pickup_hour").alias("lag_hour"),
        F.col("pickup_count").alias("lag_count"),
        F.col("coverage_status").alias("lag_status"),
        F.lit(True).alias("lag_found"),
    )
    covered_lag = F.coalesce(F.col("lag_status") == "covered", F.lit(False))
    covered_target = F.coalesce(F.col("target_status") == "covered", F.lit(False))
    reason = (
        F.when(~covered_target | F.col("actual").isNull(), "target_unavailable")
        .when(
            F.col("lag_found").isNull() & (F.col("lag_hour") < _ntz(input_start)),
            "lag_before_input",
        )
        .when(F.col("lag_found").isNull(), "lag_absent")
        .when(~covered_lag, "lag_uncovered")
        .when(F.col("lag_count").isNull(), "lag_unavailable")
    )
    joined = lagged.join(source, ["zone_id", "lag_hour"], "left").select(
        "zone_id",
        F.col("pickup_hour").alias("target_hour"),
        "lag_hour",
        F.when(covered_lag, F.col("lag_count")).alias("predicted_pickup_count"),
        F.col("actual").alias("actual_pickup_count"),
        reason.alias("exclusion_reason"),
    )
    expected = targets.count()
    found = joined.agg(
        F.count("*").alias("rows"),
        F.countDistinct("zone_id", "target_hour").alias("keys"),
    ).first()
    if found.rows != expected or found["keys"] != expected:
        raise ValueError(
            f"Lag join changed target rows: {expected} targets, "
            f"{found.rows} rows, {found['keys']} keys"
        )
    return joined


def with_split(joined, splits=SPLITS):
    hour = F.col("target_hour")
    label = None
    for name, (start, end) in splits.items():
        inside = (hour >= _ntz(start)) & (hour < _ntz(end))
        label = F.when(inside, name) if label is None else label.when(inside, name)
    frame = joined.withColumn("split", label)
    if frame.where(F.col("split").isNull()).limit(1).count():
        raise ValueError("Target hours fall outside the declared splits")
    return frame


def summarize(frame, splits=SPLITS):
    """Count scored and excluded targets, and MAE in pickups per zone-hour."""
    reason = F.col("exclusion_reason")
    error = F.abs(F.col("predicted_pickup_count") - F.col("actual_pickup_count"))
    rows = (
        frame.groupBy("split")
        .agg(
            F.count("*").alias("target_rows"),
            F.count(F.when(reason.isNull(), 1)).alias("scored_rows"),
            F.count(F.when(reason.isNotNull(), 1)).alias("excluded_rows"),
            F.count(F.when(F.col("predicted_pickup_count").isNull(), 1)).alias(
                "missing_predictions"
            ),
            F.avg(F.when(reason.isNull(), error)).alias("mae_pickups_per_zone_hour"),
            *[F.count(F.when(reason == name, 1)).alias(name) for name in EXCLUSIONS],
        )
        .collect()
    )
    found = {row["split"]: row.asDict() for row in rows}
    result = {}
    for name, (start, end) in splits.items():
        stats = found.get(name, {})
        counts = {
            key: stats.get(key, 0)
            for key in (
                "target_rows",
                "scored_rows",
                "excluded_rows",
                "missing_predictions",
            )
        }
        excluded = {key: stats.get(key, 0) for key in EXCLUSIONS}
        if (
            counts["scored_rows"] + counts["excluded_rows"] != counts["target_rows"]
            or sum(excluded.values()) != counts["excluded_rows"]
        ):
            raise ValueError(f"Scored and excluded rows do not reconcile: {name}")
        result[name] = {
            "start_inclusive": start.isoformat(),
            "end_exclusive": end.isoformat(),
            **counts,
            "excluded_by_reason": excluded,
            "mae_pickups_per_zone_hour": stats.get("mae_pickups_per_zone_hour"),
        }
    return result


def eligible_predictions(frame):
    return frame.where(F.col("exclusion_reason").isNull()).select(
        *[name for name, _ in PREDICTION_SCHEMA]
    )


def load_input(spark, root):
    folder = root / INPUT_BATCH
    marker = folder / "report.json"
    if not marker.is_file() or not (folder / "hourly").is_dir():
        raise FileNotFoundError(f"Pinned hourly report or Parquet missing: {folder}")
    if sha(marker) != INPUT_REPORT_SHA:
        raise ValueError(f"Pinned hourly report checksum mismatch: {marker}")
    report = json.loads(marker.read_text(encoding="utf-8"))
    if (
        report["report_version"] != 1
        or report["output_relative_path"] != (INPUT_BATCH / "hourly").as_posix()
        or folder.name != f"batch={zone_hourly.identity_hash(report['identity'])[:24]}"
        or report["inventory"] != zone_hourly.output_inventory(folder)
    ):
        raise ValueError(f"Pinned hourly identity or inventory mismatch: {folder}")
    frame = spark.read.parquet(str(folder / "hourly"))
    if frame.schema.jsonValue() != report["schema"]:
        raise ValueError("Hourly Parquet schema differs from the pinned report")
    zones = [row.zone_id for row in frame.select("zone_id").distinct().collect()]
    expected = dict(report["counts"])
    accepted = expected.pop("accepted_trips")
    counts = zone_hourly.validate_readback(
        frame, frame, accepted, zones, zone_hourly.START, zone_hourly.END
    )
    if counts != expected:
        raise ValueError("Hourly Parquet counts differ from the pinned report")
    return frame


def output_inventory(folder):
    return {
        path.relative_to(folder).as_posix(): {
            "bytes": path.stat().st_size,
            "sha256": sha(path),
        }
        for path in sorted((folder / "predictions").rglob("*"))
        if path.is_file()
    }


def verify_predictions(spark, folder, expected):
    saved = spark.read.parquet(str(folder / "predictions"))
    if [
        (field.name, field.dataType.simpleString()) for field in saved.schema
    ] != PREDICTION_SCHEMA:
        raise ValueError("Prediction Parquet schema mismatch")
    if (
        saved.count() != expected.count()
        or saved.exceptAll(expected).limit(1).count()
        or expected.exceptAll(saved).limit(1).count()
    ):
        raise ValueError("Saved predictions differ from the recomputed baseline")
    return saved.schema.jsonValue()


def process(data_root, *, verify_only=False):
    root = Path(data_root).resolve()
    spark = create_spark_session("january-demand-weekly-baseline")
    try:
        spark.sparkContext.setLogLevel("WARN")
        spark.conf.set("spark.sql.shuffle.partitions", "8")
        hourly = load_input(spark, root)
        scored = with_split(join_weekly_lag(hourly, hourly, zone_hourly.START)).cache()
        expected = eligible_predictions(scored)
        splits = summarize(scored)
        identity = {
            "input_hourly": (INPUT_BATCH / "hourly").as_posix(),
            "input_report": (INPUT_BATCH / "report.json").as_posix(),
            "input_report_sha256": INPUT_REPORT_SHA,
            "method": "Prediction is the same zone's pickup_count at target_hour "
            "minus seven days on the source timestamp_ntz clock.",
            "availability_assumption": AVAILABILITY,
            "eligibility": "Covered target and covered, non-null weekly lag.",
            "splits": {
                name: [start.isoformat(), end.isoformat()]
                for name, (start, end) in SPLITS.items()
            },
            "code_sha256": sha(__file__),
            "spark_version": pyspark.__version__,
            "master": spark.sparkContext.master,
        }
        folder = (
            root / OUTPUT_ROOT / f"batch={zone_hourly.identity_hash(identity)[:24]}"
        )
        marker = folder / "report.json"

        def build_report(location):
            return {
                "report_version": 1,
                "identity": identity,
                "output_relative_path": (folder / "predictions")
                .relative_to(root)
                .as_posix(),
                "target_rows": sum(s["target_rows"] for s in splits.values()),
                "eligible_rows": sum(s["scored_rows"] for s in splits.values()),
                "splits": splits,
                "schema": verify_predictions(spark, location, expected),
                "inventory": output_inventory(location),
            }

        def verify_published():
            if not marker.is_file():
                raise FileNotFoundError(f"Publication marker missing; inspect {marker}")
            saved = json.loads(marker.read_text(encoding="utf-8"))
            if saved != build_report(folder):
                raise ValueError(f"Baseline report and readback disagree: {folder}")
            return saved

        if verify_only:
            report, status = verify_published(), "verified"
        else:
            folder.parent.mkdir(parents=True, exist_ok=True)
            lock = folder.with_suffix(".lock")
            with lock.open("x") as stream:
                try:
                    stream.write(
                        f"PID {os.getpid()} at {datetime.now(UTC).isoformat()}\n"
                    )
                    stream.flush()
                    if folder.exists():
                        report, status = verify_published(), "reused"
                    else:
                        with tempfile.TemporaryDirectory(
                            prefix=".stage-", dir=folder.parent
                        ) as name:
                            stage = Path(name)
                            expected.coalesce(1).sortWithinPartitions(
                                "target_hour", "zone_id"
                            ).write.mode("errorifexists").parquet(
                                str(stage / "predictions")
                            )
                            staged_marker = stage / "report.json.part"
                            with staged_marker.open("w", encoding="utf-8") as output:
                                json.dump(
                                    build_report(stage),
                                    output,
                                    indent=2,
                                    allow_nan=False,
                                )
                                output.write("\n")
                                output.flush()
                                os.fsync(output.fileno())
                            folder.mkdir()
                            (stage / "predictions").rename(folder / "predictions")
                            publish_no_replace(staged_marker, marker)
                        report, status = verify_published(), "published"
                finally:
                    stream.close()
                    lock.unlink()
        return {"status": status, "report_path": str(marker), "report": report}
    finally:
        spark.stop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", default="/app/data")
    parser.add_argument(
        "--verify-only",
        action="store_true",
        help="Verify an existing baseline output without writing",
    )
    args = parser.parse_args()
    try:
        result = process(args.data_root, verify_only=args.verify_only)
        result["report"] = {
            key: value
            for key, value in result["report"].items()
            if key not in {"inventory", "schema"}
        }
        if not args.verify_only:
            mlflow_logging.log_training_run(
                result["report"],
                run_name="weekly_demand_baseline",
                model_name="demand-weekly-baseline",
            )
        print(json.dumps(result, indent=2, allow_nan=False))
    except Exception:
        logging.exception("January weekly demand baseline failed")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
