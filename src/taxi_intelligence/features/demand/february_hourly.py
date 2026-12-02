"""Publish an isolated February 2024 hourly demand grid from the accepted batch."""

import argparse
import json
from datetime import datetime
from pathlib import Path

from pyspark.sql import functions as F
from pyspark.sql.types import TimestampNTZType

from taxi_intelligence.features import zone_hourly as hourly
from taxi_intelligence.ingestion.inspect import create_spark_session
from taxi_intelligence.models.demand import model as shared
from taxi_intelligence.processing import batch, zones

ACCEPTED_BATCH = Path(
    "processed/yellow/year=2024/month=02/v1/batch=524cf7ef7ead9693d266e5f4"
)
ACCEPTED_SHA = "0852577d984348d57c06150c3172bea5d7cd94373a95607726489deda0040679"
OUTPUT_ROOT = Path("demand/yellow/year=2024/month=02/v1")
START, END = hourly.END, datetime(2024, 3, 1)
LOOKUP = Path("reference/taxi_zones/taxi_zone_lookup.csv")


def process(spark, root, *, verify_only=False):
    source, report = shared.verify_pinned(
        root, ACCEPTED_BATCH, ACCEPTED_SHA, batch.inventory
    )
    reference, facts = zones.read_lookup(root / LOOKUP, report["contract"])
    shared.require(
        facts == report["lookup"]["facts"],
        "February geographic lookup differs from validation",
    )
    zone_ids = sorted(row["LocationID"] for row in reference if row["geographic"])
    source_rows = spark.read.parquet(str(source / "accepted"))
    shared.require(
        isinstance(
            source_rows.schema["tpep_pickup_datetime"].dataType, TimestampNTZType
        )
        and source_rows.schema.jsonValue() == report["output_schema"],
        "February accepted schema changed",
    )
    eligible = (
        F.col("PULocationID").isin(zone_ids)
        & shared.in_window("tpep_pickup_datetime", (START, END))
        & (F.size("rejection_reasons") == 0)
        & (F.col("validation_run_id") == report["run_id"])
        & (F.col("source_sha256") == report["identity"]["raw_sha256"])
        & (F.col("pickup_zone_status") == "geographic")
        & (F.col("validation_contract") == report["contract"]["contract_id"] + ":v1")
    )
    actual = source_rows.agg(F.count("*"), F.count(F.when(eligible, 1))).first()
    accepted_count = report["counts"]["accepted"]
    shared.require(
        actual[0] == actual[1] == accepted_count,
        "February accepted provenance/count mismatch",
    )
    expected = hourly.aggregate_pickups(
        source_rows.select("PULocationID", "tpep_pickup_datetime"),
        hourly.zone_hour_grid(spark, zone_ids, START, END),
    ).cache()
    identity = {
        "accepted_batch": ACCEPTED_BATCH.as_posix(),
        "accepted_report_sha256": ACCEPTED_SHA,
        "zone_reference": facts,
        "window": [START.isoformat(), END.isoformat()],
        "coverage": "Verified monthly input covers all February dates; no known gaps. Covered zero counts no recorded pickups; missing source coverage remains null.",
        "code_sha256": batch.sha(__file__),
        "spark": spark.version,
    }
    folder = root / OUTPUT_ROOT / f"batch={hourly.identity_hash(identity)[:24]}"

    def produce(stage):
        expected.write.parquet(str(stage / "hourly"))
        return ["hourly"]

    def rebuild(location):
        frame = spark.read.parquet(str(location / "hourly"))
        return {
            "report_version": 1,
            "identity": identity,
            "output_relative_path": (folder / "hourly").relative_to(root).as_posix(),
            "schema": frame.schema.jsonValue(),
            "counts": {
                "accepted_trips": accepted_count,
                **hourly.validate_readback(
                    frame, expected, accepted_count, zone_ids, START, END
                ),
            },
            "inventory": hourly.output_inventory(location),
        }

    try:
        status, saved = shared.publish(
            folder, produce, rebuild, verify_only=verify_only
        )
        return folder, {"status": status, **saved}
    finally:
        expected.unpersist()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    spark = create_spark_session("february-demand-hourly")
    try:
        spark.sparkContext.setLogLevel("WARN")
        spark.conf.set("spark.sql.shuffle.partitions", "8")
        folder, report = process(spark, Path("/app/data"), verify_only=args.verify_only)
        print(
            json.dumps({"report_path": str(folder / "report.json"), **report}, indent=2)
        )
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
