"""Read every column of the acquired file with Spark; report, never clean."""

import argparse
import json
import logging
import os
import re

from pyspark.sql import SparkSession
from pyspark.sql import functions as F


def create_spark_session(app_name="tlc-raw-inspection"):
    master = os.environ.get("SPARK_MASTER", "local[2]")
    if not re.fullmatch(r"local\[[1-9][0-9]*\]", master):
        raise ValueError("SPARK_MASTER must be local[N]")
    spark = (
        SparkSession.builder.master(master)
        .appName(app_name)
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.parquet.inferTimestampNTZ.enabled", "true")
        .config("spark.sql.parquet.aggregatePushdown", "false")
        .config("spark.ui.enabled", "false")
        .config("spark.driver.host", "127.0.0.1")
        .getOrCreate()
    )
    return spark


def inspect_file(path, month, *, spark=None):
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month):
        raise ValueError("Month must be YYYY-MM")
    year, number = map(int, month.split("-"))
    following = f"{year + (number == 12):04d}-{number % 12 + 1:02d}-01"
    owns_session = spark is None
    spark = spark if spark is not None else create_spark_session()
    try:
        spark.sparkContext.setLogLevel("WARN")
        frame = spark.read.parquet(path)
        pickup = F.col("tpep_pickup_datetime")
        # Non-null counts force decoding of every source column, not footer-only count.
        checks = [
            F.count(F.col(name)).alias(f"column_{i}")
            for i, name in enumerate(frame.columns)
        ]
        stats = (
            frame.agg(
                F.count("*").alias("rows"),
                F.min(pickup).alias("pickup_min"),
                F.max(pickup).alias("pickup_max"),
                F.count(F.when(pickup.isNull(), 1)).alias("null_pickups"),
                F.count(
                    F.when(
                        (pickup < F.lit(month + "-01")) | (pickup >= F.lit(following)),
                        1,
                    )
                ).alias("out_of_month_pickups"),
                *checks,
            )
            .first()
            .asDict()
        )
        counts = {
            name: stats.pop(f"column_{i}") for i, name in enumerate(frame.columns)
        }
        return {
            "file": path,
            "intended_month": month,
            "spark_version": spark.version,
            "session_timezone": "UTC",
            "schema": frame.schema.jsonValue(),
            "interpretation": "Raw calendar values; NTZ inferred where Parquet marks no UTC adjustment. UTC session for deterministic display only; no claim source timestamps are UTC or DST policy approved.",
            "observations": stats,
            "non_null_counts": counts,
        }
    finally:
        if owns_session:
            spark.stop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", required=True)
    parser.add_argument("--month", default="2024-01")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    try:
        print(json.dumps(inspect_file(args.file, args.month), default=str, indent=2))
    except Exception:
        logging.exception("Read-only raw inspection failed")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
