"""Publish and verify January 2024 Yellow Taxi pickup targets by zone and hour."""

import argparse
import hashlib
import json
import logging
import os
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pyspark
from pyspark.sql import functions as F
from pyspark.sql.types import IntegralType, TimestampNTZType

from taxi_intelligence.ingestion.acquire import publish_no_replace
from taxi_intelligence.ingestion.inspect import create_spark_session
from taxi_intelligence.processing import batch

VALIDATION_ROOT = Path("processed/yellow/year=2024/month=01/v1")
PINNED_REPORT = VALIDATION_ROOT / "batch=8e64286012e892812aeae741/report.json"
OUTPUT_ROOT = Path("demand/yellow/year=2024/month=01/v1")
START, END = datetime(2024, 1, 1), datetime(2024, 2, 1)
HOUR = timedelta(hours=1)
SOURCE_HASHES = {
    "raw_sha256": "c4d59da7bbc8abaeeeb1727947ee93d9891a71acb42854bd80db1571b2030510",
    "lookup_sha256": "1a99e105092230f8620f301edcca7f80d3080642ff404d28ed957d3fa222c8ed",
    "contract_sha256": "2db7ac1079105819bc0975da05866b7c2752108c77d99c93f7be3b6b72e11d16",
}
COVERAGE = {
    "basis": "The verified January TLC monthly source, receipt and validation batch cover "
    "the intended month for historical target construction. No source gaps are documented.",
    "limit": "Monthly input coverage does not establish that every real pickup was reported "
    "or establish the issue-time availability of historical records.",
    "covered": "Observed count, including zero for no recorded pickups.",
    "missing": "Known uncovered hour, with a null target.",
    "known_missing_hours": [],
}
SCHEMA = [
    ("zone_id", "int"),
    ("pickup_hour", "timestamp_ntz"),
    ("pickup_count", "bigint"),
    ("coverage_status", "string"),
]


def identity_hash(identity):
    return hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()


def load_input(data_root, input_report):
    root = Path(data_root).resolve()
    path = (root / input_report).resolve()
    if not path.is_file():
        raise ValueError(f"January validation report missing: {path}")
    report_bytes = path.read_bytes()
    report = json.loads(report_bytes)
    identity = report["identity"]
    expected_folder = VALIDATION_ROOT / f"batch={identity_hash(identity)[:24]}"
    if (
        report["report_version"] != 1
        or path != root / expected_folder / "report.json"
        or report["output_relative_path"] != expected_folder.as_posix()
    ):
        raise ValueError("January validation report path/identity mismatch")
    context = batch.inputs(root)
    local = context["identity"]
    source_fields = [
        "source",
        "receipt_sha256",
        "lookup_receipt_sha256",
        *SOURCE_HASHES,
    ]
    if (
        any(identity[field] != local[field] for field in source_fields)
        or any(identity[field] != value for field, value in SOURCE_HASHES.items())
        or report["contract"] != context["contract"]
        or report["lookup"]["facts"] != context["lookup_facts"]
    ):
        raise ValueError(
            "January source, validation contract or zone reference mismatch"
        )
    if path != root / PINNED_REPORT and path.parent != context["folder"]:
        raise ValueError(
            "Replacement report must come from this checkout's validation run"
        )
    if batch.inventory(path.parent) != report["inventory"]:
        raise ValueError("January validation batch inventory mismatch")
    counts = report["counts"]
    if (
        counts["input"] != context["source_facts"]["metadata_rows"]
        or counts["accepted"] + counts["quarantined"] != counts["input"]
        or not all(
            report["validation"].get(check) is True
            for check in (
                "count_reconciliation",
                "source_multiset_preserved_both_directions",
                "annotations_recomputed_and_matched",
                "eligibility_and_reasons_checked",
            )
        )
    ):
        raise ValueError(
            "January validation report lacks reconciled preservation evidence"
        )
    return context, path, report, hashlib.sha256(report_bytes).hexdigest()


def accepted_pickups(spark, folder, report, zones):
    accepted = spark.read.parquet(str(folder / "accepted"))
    pickup, zone = F.col("tpep_pickup_datetime"), F.col("PULocationID")
    if (
        accepted.schema.jsonValue() != report["output_schema"]
        or not isinstance(
            accepted.schema["tpep_pickup_datetime"].dataType, TimestampNTZType
        )
        or not isinstance(accepted.schema["PULocationID"].dataType, IntegralType)
    ):
        raise ValueError(
            "Accepted schema mismatch: expected NTZ pickup and integral zone"
        )
    valid = (
        (pickup >= F.lit(START).cast("timestamp_ntz"))
        & (pickup < F.lit(END).cast("timestamp_ntz"))
        & zone.isin(zones)
        & (F.size("rejection_reasons") == 0)
        & (F.col("pickup_zone_status") == "geographic")
        & (F.col("validation_run_id") == report["run_id"])
        & (F.col("validation_contract") == report["contract"]["contract_id"] + ":v1")
        & (F.col("source_sha256") == report["identity"]["raw_sha256"])
    )
    totals = accepted.agg(
        F.count("*").alias("accepted"),
        F.count(F.when(valid, 1)).alias("eligible"),
    ).first()
    if totals.accepted != report["counts"]["accepted"]:
        raise ValueError(
            "Readback accepted row count differs from the validation report"
        )
    if totals.eligible != totals.accepted:
        raise ValueError(
            "Accepted rows violate January eligibility or batch provenance"
        )
    return accepted.select(pickup, zone), totals.accepted


def zone_hour_grid(spark, zones, start, end, missing_hours=()):
    if (
        start.tzinfo is not None
        or end.tzinfo is not None
        or start >= end
        or start != start.replace(minute=0, second=0, microsecond=0)
        or (end - start) % HOUR
    ):
        raise ValueError("Coverage requires a positive, hour-aligned NTZ interval")
    if not zones or len(zones) != len(set(zones)):
        raise ValueError("Geographic zone keys must be nonempty and unique")
    hours = [start + i * HOUR for i in range((end - start) // HOUR)]
    missing = set(missing_hours)
    if not missing.issubset(hours):
        raise ValueError("Known gaps must be hours inside the coverage interval")
    time_grid = spark.createDataFrame(
        [(hour, "missing" if hour in missing else "covered") for hour in hours],
        "pickup_hour timestamp_ntz, coverage_status string",
    )
    zone_grid = spark.createDataFrame([(zone,) for zone in zones], "zone_id int")
    return zone_grid.crossJoin(time_grid)


def aggregate_pickups(pickups, grid):
    pickup = F.col("tpep_pickup_datetime")
    # Construct the hour directly as NTZ from calendar fields.
    hour = F.make_timestamp_ntz(
        F.year(pickup),
        F.month(pickup),
        F.dayofmonth(pickup),
        F.hour(pickup),
        F.lit(0),
        F.lit(0),
    )
    counts = pickups.groupBy(
        F.col("PULocationID").cast("int").alias("zone_id"), hour.alias("pickup_hour")
    ).count()
    return grid.join(counts, ["zone_id", "pickup_hour"], "left").select(
        "zone_id",
        "pickup_hour",
        F.when(
            F.col("coverage_status") == "covered", F.coalesce("count", F.lit(0))
        ).alias("pickup_count"),
        "coverage_status",
    )


def validate_readback(frame, expected, accepted_count, zones, start, end):
    if [
        (field.name, field.dataType.simpleString()) for field in frame.schema
    ] != SCHEMA:
        raise ValueError("Hourly output schema mismatch")
    status, count, hour = map(F.col, ["coverage_status", "pickup_count", "pickup_hour"])
    stats = (
        frame.agg(
            F.count("*").alias("zone_hours"),
            F.countDistinct("zone_id", "pickup_hour").alias("unique_keys"),
            F.countDistinct("zone_id").alias("zones"),
            F.countDistinct(hour).alias("hours"),
            F.min(hour).alias("first_hour"),
            F.max(hour).alias("last_hour"),
            F.count(F.when(status == "covered", 1)).alias("covered_zone_hours"),
            F.count(F.when(status == "missing", 1)).alias("missing_zone_hours"),
            F.count(F.when(count == 0, 1)).alias("zero_zone_hours"),
            F.count(F.when(count > 0, 1)).alias("positive_zone_hours"),
            F.count(F.when(count.isNull(), 1)).alias("null_targets"),
            F.coalesce(F.sum(count), F.lit(0)).alias("pickup_count_sum"),
            F.count(
                F.when(
                    ((status == "covered") & count.isNotNull() & (count >= 0))
                    | ((status == "missing") & count.isNull()),
                    1,
                )
            ).alias("valid_targets"),
        )
        .first()
        .asDict()
    )
    hours = (end - start) // HOUR
    if (
        stats["zone_hours"] != len(zones) * hours
        or stats["unique_keys"] != stats["zone_hours"]
        or stats["zones"] != len(zones)
        or stats["hours"] != hours
        or stats["first_hour"] != start
        or stats["last_hour"] != end - HOUR
        or stats.pop("valid_targets") != stats["zone_hours"]
    ):
        raise ValueError(
            "Hourly grid keys, bounds or coverage/count semantics mismatch"
        )
    if stats["pickup_count_sum"] != accepted_count:
        raise ValueError("Hourly pickup counts do not reconcile to accepted rows")
    # The verified equal cardinality plus this multiset difference proves exact readback.
    if frame.exceptAll(expected).limit(1).count():
        raise ValueError("Published zone-hour values differ from the aggregation")
    for key in ("first_hour", "last_hour"):
        stats[key] = stats[key].isoformat()
    return stats


def output_inventory(folder):
    return {
        path.relative_to(folder).as_posix(): {
            "bytes": path.stat().st_size,
            "sha256": batch.sha(path),
        }
        for path in sorted((folder / "hourly").rglob("*"))
        if path.is_file()
    }


def process(data_root, input_report=PINNED_REPORT, *, verify_only=False):
    context, report_path, source, report_sha = load_input(data_root, input_report)
    root = context["root"]
    zones = [row["LocationID"] for row in context["rows"] if row["geographic"]]
    identity = {
        "input_report": report_path.relative_to(root).as_posix(),
        "input_report_sha256": report_sha,
        "input_batch": report_path.parent.name,
        "input_validation_run_id": source["run_id"],
        "raw_sha256": source["identity"]["raw_sha256"],
        "validation_contract_sha256": source["identity"]["contract_sha256"],
        "zone_reference": context["lookup_facts"],
        "zone_receipt_sha256": source["identity"]["lookup_receipt_sha256"],
        "start_inclusive": START.isoformat(),
        "end_exclusive": END.isoformat(),
        "coverage": COVERAGE,
        "code_sha256": batch.sha(__file__),
        "spark_version": pyspark.__version__,
        "master": os.environ.get("SPARK_MASTER", "local[2]"),
        "shuffle_partitions": 8,
    }
    folder = root / OUTPUT_ROOT / f"batch={identity_hash(identity)[:24]}"
    marker = folder / "report.json"
    output_path = (folder / "hourly").relative_to(root).as_posix()

    spark = create_spark_session("january-hourly-pickup-targets")
    try:
        spark.sparkContext.setLogLevel("WARN")
        spark.conf.set(
            "spark.sql.shuffle.partitions", str(identity["shuffle_partitions"])
        )
        if report_path != root / PINNED_REPORT:
            batch.verify_published(spark, context)
        pickups, accepted_count = accepted_pickups(
            spark, report_path.parent, source, zones
        )
        missing = [
            datetime.fromisoformat(hour) for hour in COVERAGE["known_missing_hours"]
        ]
        grid = zone_hour_grid(spark, zones, START, END, missing)
        expected = aggregate_pickups(pickups, grid).cache()

        def readback(location):
            frame = spark.read.parquet(str(location / "hourly"))
            counts = validate_readback(
                frame, expected, accepted_count, zones, START, END
            )
            return frame, counts

        def verify_published():
            if not marker.is_file():
                raise ValueError(f"Missing publication marker; inspect {marker}")
            saved = json.loads(marker.read_text(encoding="utf-8"))
            if (
                saved["report_version"] != 1
                or saved["identity"] != identity
                or saved["output_relative_path"] != output_path
                or saved["inventory"] != output_inventory(folder)
            ):
                raise ValueError("Hourly publication identity or inventory mismatch")
            frame, counts = readback(folder)
            if (
                saved["counts"] != {"accepted_trips": accepted_count, **counts}
                or saved["schema"] != frame.schema.jsonValue()
            ):
                raise ValueError("Hourly report and Parquet readback disagree")
            return saved

        if verify_only:
            result, status = verify_published(), "verified"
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
                        result, status = verify_published(), "reused"
                    else:
                        with tempfile.TemporaryDirectory(
                            prefix=".stage-", dir=folder.parent
                        ) as name:
                            stage = Path(name)
                            expected.write.mode("errorifexists").parquet(
                                str(stage / "hourly")
                            )
                            frame, counts = readback(stage)
                            result = {
                                "report_version": 1,
                                "identity": identity,
                                "created_utc": datetime.now(UTC).isoformat(),
                                "output_relative_path": output_path,
                                "schema": frame.schema.jsonValue(),
                                "counts": {"accepted_trips": accepted_count, **counts},
                                "inventory": output_inventory(stage),
                            }
                            staged_marker = stage / "report.json.part"
                            with staged_marker.open("w", encoding="utf-8") as output:
                                json.dump(result, output, indent=2, allow_nan=False)
                                output.write("\n")
                                output.flush()
                                os.fsync(output.fileno())
                            folder.mkdir()
                            (stage / "hourly").rename(folder / "hourly")
                            publish_no_replace(staged_marker, marker)
                        result, status = verify_published(), "published"
                finally:
                    stream.close()
                    lock.unlink()
        return {"status": status, "report_path": str(marker), "report": result}
    finally:
        spark.stop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", default="/app/data")
    parser.add_argument(
        "--input-report",
        default=PINNED_REPORT,
        type=Path,
        help="Exact validation report, relative to data root or absolute",
    )
    parser.add_argument(
        "--verify-only",
        action="store_true",
        help="Read an existing output without writing",
    )
    args = parser.parse_args()
    try:
        print(
            json.dumps(
                process(
                    args.data_root, args.input_report, verify_only=args.verify_only
                ),
                indent=2,
                allow_nan=False,
            )
        )
    except Exception:
        logging.exception("January hourly pickup job failed")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
