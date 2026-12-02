"""Route-and-time median fare rule against the plain route median, Jan-Feb 2024.

Steps run in order: select (train and validation only), then score (Feb 22-29).
Recorded pickup time stands in for the requested pickup time.
"""

import argparse
import hashlib
import json
import logging
import os
import tempfile
from datetime import UTC, datetime
from pathlib import Path

import pyspark
from pyspark import StorageLevel
from pyspark.sql import functions as F

from taxi_intelligence.ingestion.acquire import publish_no_replace
from taxi_intelligence.ingestion.inspect import create_spark_session
from taxi_intelligence.models import fare_baseline
from taxi_intelligence.processing.batch import inventory as accepted_inventory
from taxi_intelligence.processing.zones import read_lookup

PROCESSED = "processed/yellow/year=2024"
BATCHES = {
    "2024-01": {
        "folder": f"{PROCESSED}/month=01/v1/batch=8e64286012e892812aeae741",
        "report_sha256": "e5c77c16a8815472ffee52f0267fa25a57d68af733bef1fdb6a0db068d2c381d",
        "window": (datetime(2024, 1, 1), datetime(2024, 2, 1)),
    },
    "2024-02": {
        "folder": f"{PROCESSED}/month=02/v1/batch=524cf7ef7ead9693d266e5f4",
        "report_sha256": "0852577d984348d57c06150c3172bea5d7cd94373a95607726489deda0040679",
        "window": (datetime(2024, 2, 1), datetime(2024, 3, 1)),
    },
}
ZONE_LOOKUP = "reference/taxi_zones/taxi_zone_lookup.csv"
ZONE_LOOKUP_SHA256 = "1a99e105092230f8620f301edcca7f80d3080642ff404d28ed957d3fa222c8ed"
SPLITS = {
    "train": (datetime(2024, 1, 1), datetime(2024, 2, 15)),
    "validation": (datetime(2024, 2, 15), datetime(2024, 2, 22)),
    "test": (datetime(2024, 2, 22), datetime(2024, 3, 1)),
}
# (name, first hour, hour after the last)
TIME_OF_DAY = (
    ("overnight", 0, 6),
    ("morning", 6, 10),
    ("midday", 10, 16),
    ("evening", 16, 20),
    ("night", 20, 24),
)
MIN_BUCKET_SIZES = (1, 2, 5, 10, 20, 30, 50, 100, 200, 500, 1000)
ROUTE = ["pickup_zone_id", "dropoff_zone_id"]
BUCKET = [*ROUTE, "day_type", "time_of_day"]
TRIP_COLUMNS = ["pickup_time", *ROUTE, "fare_amount"]
OUTPUT_ROOT = Path("fare-time-median/2024-01_02/v1")  # under artifacts
TABLES = ("route-medians", "bucket-medians")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def identity_hash(identity):
    return hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()


def _ntz(value):
    return F.lit(value.isoformat()).cast("timestamp_ntz")


def in_window(column, window):
    return (F.col(column) >= _ntz(window[0])) & (F.col(column) < _ntz(window[1]))


def same_rows(left, right):
    """Multiset equality, so repeated trip occurrences must match in number."""
    return not (
        left.exceptAll(right).limit(1).count() or right.exceptAll(left).limit(1).count()
    )


def load_batch(spark, root, month):
    pinned = BATCHES[month]
    folder = root / pinned["folder"]
    marker = folder / "report.json"
    require(marker.is_file(), f"Pinned {month} validation report missing: {marker}")
    require(sha(marker) == pinned["report_sha256"], f"{month} report checksum mismatch")
    report = json.loads(marker.read_text(encoding="utf-8"))
    counts = report["counts"]
    require(
        folder.name == f"batch={identity_hash(report['identity'])[:24]}"
        and report["output_relative_path"] == pinned["folder"]
        and counts["accepted"] + counts["quarantined"] == counts["input"]
        and all(value is True for value in report["validation"].values())
        and accepted_inventory(folder) == report["inventory"],
        f"Pinned {month} batch identity, checks or inventory did not verify",
    )
    rows, facts = read_lookup(root / ZONE_LOOKUP, report["contract"])
    require(
        facts["sha256"] == ZONE_LOOKUP_SHA256 and facts == report["lookup"]["facts"],
        f"Zone lookup differs from the {month} batch",
    )
    accepted = spark.read.parquet(str(folder / "accepted"))
    require(
        accepted.schema.jsonValue() == report["output_schema"],
        f"{month} accepted schema differs from its report",
    )
    zones = [row["LocationID"] for row in rows if row["geographic"]]
    return accepted, zones, report


def apply_rules(accepted, zones):
    """The existing fare eligibility rules, flagged so exclusions can be counted."""
    trips = accepted.select(
        F.col("tpep_pickup_datetime").alias("pickup_time"),
        F.col("PULocationID").cast("int").alias("pickup_zone_id"),
        F.col("DOLocationID").cast("int").alias("dropoff_zone_id"),
        F.col("fare_amount").cast("double").alias("fare_amount"),
    )
    fare = F.col("fare_amount")
    return trips.withColumn(
        "_geographic",
        F.coalesce(F.col("dropoff_zone_id").isin(*zones), F.lit(False)),
    ).withColumn(
        "_bad_fare",
        fare.isNull() | F.isnan(fare) | (F.abs(fare) == float("inf")) | (fare <= 0),
    )


def eligible_rows(flagged):
    return flagged.where(F.col("_geographic") & ~F.col("_bad_fare")).select(
        *TRIP_COLUMNS
    )


def exclusions(flagged):
    bad_zone, bad_fare = ~F.col("_geographic"), F.col("_bad_fare")
    counts = (
        flagged.agg(
            F.count("*").alias("accepted_rows"),
            F.count(F.when(bad_zone, 1)).alias("dropoff_not_geographic_rows"),
            F.count(F.when(bad_fare, 1)).alias("fare_not_finite_positive_rows"),
            F.count(F.when(bad_zone & bad_fare, 1)).alias("both_rules_rows"),
            F.count(F.when(bad_zone | bad_fare, 1)).alias("excluded_rows"),
            F.count(F.when(~bad_zone & ~bad_fare, 1)).alias("eligible_rows"),
        )
        .first()
        .asDict()
    )
    require(
        counts["eligible_rows"] + counts["excluded_rows"] == counts["accepted_rows"],
        "Eligibility counts do not reconcile",
    )
    return counts


def flagged_trips(spark, root, before):
    """Both months, keeping only pickups before the given instant."""
    parts = []
    for month in BATCHES:
        accepted, zones, report = load_batch(spark, root, month)
        window = BATCHES[month]["window"]
        flagged = apply_rules(accepted, zones)
        require(
            not flagged.where(
                F.col("pickup_time").isNull() | ~in_window("pickup_time", window)
            )
            .limit(1)
            .count(),
            f"{month} accepted pickups fall outside the month",
        )
        if month == "2024-01":
            reference, _ = fare_baseline.prepare_eligible_january_rows(
                accepted, zones, report["counts"]["accepted"]
            )
            require(
                same_rows(eligible_rows(flagged), reference),
                "Eligibility differs from the existing January fare rules",
            )
        parts.append(flagged.where(F.col("pickup_time") < _ntz(before)))
    return parts[0].unionByName(parts[1])


def add_keys(trips):
    """Day type and time of day from the NTZ pickup clock."""
    hour = F.hour("pickup_time")
    time_of_day = None
    for name, first, end in TIME_OF_DAY:
        inside = (hour >= first) & (hour < end)
        time_of_day = (
            F.when(inside, name)
            if time_of_day is None
            else time_of_day.when(inside, name)
        )
    return trips.select(
        "*",
        F.when(F.expr("weekday(pickup_time)") >= 5, "weekend")
        .otherwise("weekday")
        .alias("day_type"),
        time_of_day.alias("time_of_day"),
    )


def fit_medians(training):
    """Route medians, bucket medians and the overall median from training rows."""
    medians, overall = fare_baseline.calculate_training_medians(training)
    routes = medians.join(
        training.groupBy(*ROUTE).agg(F.count("*").alias("route_rows")), ROUTE
    )
    buckets = training.groupBy(*BUCKET).agg(
        F.count("*").alias("bucket_rows"),
        F.percentile_approx("fare_amount", 0.5, fare_baseline.MEDIAN_ACCURACY).alias(
            "bucket_median_usd"
        ),
    )
    return routes, buckets, overall


def attach(trips, routes, buckets, overall):
    """One row per trip with the plain route prediction and its bucket evidence."""
    expected = trips.count()
    joined = (
        trips.join(routes, ROUTE, "left")
        .join(buckets, BUCKET, "left")
        .select(
            *trips.columns,
            F.col("route_median_usd").isNotNull().alias("route_seen"),
            F.coalesce("route_median_usd", F.lit(overall)).alias("plain_usd"),
            F.coalesce("bucket_rows", F.lit(0)).alias("bucket_rows"),
            "bucket_median_usd",
        )
    )
    require(joined.count() == expected, "Median joins changed the trip row count")
    return joined


def rule_prediction(minimum):
    return F.when(
        F.col("bucket_rows") >= minimum, F.col("bucket_median_usd")
    ).otherwise(F.col("plain_usd"))


def _error_sum(prediction, condition=None):
    # Exact decimal sums keep the metric independent of Spark's merge order.
    error = F.abs(F.col("fare_amount") - prediction).cast("decimal(30,12)")
    return F.sum(error if condition is None else F.when(condition, error))


def _ratio(total, rows):
    return float(total) / rows if rows else None


def evaluate(frame, minimums):
    """MAE and fallback rates for the plain median and each minimum bucket size."""
    columns = [
        F.count("*").alias("rows"),
        F.count(F.when(~F.col("route_seen"), 1)).alias("unseen"),
        _error_sum(F.col("plain_usd")).alias("plain"),
    ]
    for minimum in minimums:
        columns += [
            F.count(F.when(F.col("bucket_rows") >= minimum, 1)).alias(f"n{minimum}"),
            _error_sum(rule_prediction(minimum)).alias(f"e{minimum}"),
        ]
    totals = frame.agg(*columns).first()
    rows, unseen = totals["rows"], totals["unseen"]
    require(rows > 0, "No eligible trips to evaluate")
    plain = _ratio(totals["plain"], rows)
    result = {
        "rows": rows,
        "plain_route_median": {
            "mae_usd": plain,
            "overall_fallback_rows": unseen,
            "overall_fallback_rate": unseen / rows,
        },
        "time_bucket_rule": [],
    }
    for minimum in minimums:
        used = totals[f"n{minimum}"]
        sparse = rows - unseen - used
        require(sparse >= 0, "A bucket was used for an unseen route")
        mae = _ratio(totals[f"e{minimum}"], rows)
        result["time_bucket_rule"].append(
            {
                "minimum_bucket_rows": minimum,
                "mae_usd": mae,
                "minus_plain_route_median_usd": mae - plain,
                "bucket_median_rows": used,
                "bucket_median_rate": used / rows,
                "route_fallback_rows": sparse,
                "route_fallback_rate": sparse / rows,
                "overall_fallback_rows": unseen,
                "overall_fallback_rate": unseen / rows,
            }
        )
    return result


def by_source(frame, minimum):
    """Both estimators on the rows each level of the frozen rule serves."""
    used = F.col("bucket_rows") >= minimum
    seen = F.col("route_seen")
    sources = {
        "bucket_median": used,
        "route_fallback": seen & ~used,
        "overall_fallback": ~seen,
    }
    columns = []
    for name, condition in sources.items():
        columns += [
            F.count(F.when(condition, 1)).alias(f"{name}_rows"),
            _error_sum(F.col("plain_usd"), condition).alias(f"{name}_plain"),
            _error_sum(rule_prediction(minimum), condition).alias(f"{name}_rule"),
        ]
    totals = frame.agg(*columns).first()
    result = {}
    for name in sources:
        rows = totals[f"{name}_rows"]
        result[name] = {
            "rows": rows,
            "plain_route_median_mae_usd": _ratio(totals[f"{name}_plain"], rows)
            if rows
            else None,
            "time_bucket_rule_mae_usd": _ratio(totals[f"{name}_rule"], rows)
            if rows
            else None,
        }
    return result


def select_minimum(table):
    """Lowest validation MAE; a tie takes the larger minimum bucket size."""
    return min(table, key=lambda row: (row["mae_usd"], -row["minimum_bucket_rows"]))


def inventory(folder, names):
    return {
        path.relative_to(folder).as_posix(): {
            "bytes": path.stat().st_size,
            "sha256": sha(path),
        }
        for name in names
        for path in sorted((folder / name).rglob("*"))
        if path.is_file()
    }


def publish(folder, marker_name, produce, rebuild, *, verify_only):
    """Stage, mark and verify an immutable batch; an existing one is only verified."""
    marker = folder / marker_name

    def verified():
        if not marker.is_file():
            raise FileNotFoundError(f"Publication marker missing; inspect {marker}")
        saved = json.loads(marker.read_text(encoding="utf-8"))
        current = json.loads(json.dumps(rebuild(folder)))
        require(
            {k: v for k, v in saved.items() if k != "created_utc"} == current,
            f"Report and readback disagree: {folder}",
        )
        return saved

    if verify_only:
        return "verified", verified()
    folder.parent.mkdir(parents=True, exist_ok=True)
    lock = folder.with_suffix(".lock")
    with lock.open("x") as stream:
        try:
            stream.write(f"PID {os.getpid()} at {datetime.now(UTC).isoformat()}\n")
            stream.flush()
            if folder.exists():
                return "reused", verified()
            with tempfile.TemporaryDirectory(
                prefix=".stage-", dir=folder.parent
            ) as name:
                stage = Path(name)
                parts = produce(stage)
                report = {
                    **rebuild(stage),
                    "created_utc": datetime.now(UTC).isoformat(),
                }
                staged_marker = stage / f"{marker_name}.part"
                with staged_marker.open("w", encoding="utf-8") as output:
                    json.dump(report, output, indent=2, allow_nan=False)
                    output.write("\n")
                    output.flush()
                    os.fsync(output.fileno())
                folder.mkdir()
                for part in parts:
                    (stage / part).rename(folder / part)
                publish_no_replace(staged_marker, marker)
            return "published", verified()
        finally:
            stream.close()
            lock.unlink()


def rule_identity():
    return {
        "batches": {
            month: {key: pinned[key] for key in ("folder", "report_sha256")}
            for month, pinned in BATCHES.items()
        },
        "zone_lookup_sha256": ZONE_LOOKUP_SHA256,
        "splits": {k: [v.isoformat() for v in window] for k, window in SPLITS.items()},
        "day_type": "weekend = Saturday or Sunday; all other days weekday",
        "time_of_day": [list(entry) for entry in TIME_OF_DAY],
        "minimum_bucket_sizes": list(MIN_BUCKET_SIZES),
        "selection": "lowest validation MAE; tie takes the larger minimum",
        "median_method": "Spark percentile_approx",
        "median_accuracy": fare_baseline.MEDIAN_ACCURACY,
        "code_sha256": sha(__file__),
        "baseline_code_sha256": sha(fare_baseline.__file__),
        "spark_version": pyspark.__version__,
    }


def rule_folder(artifacts):
    return artifacts / OUTPUT_ROOT / f"rule-batch={identity_hash(rule_identity())[:24]}"


def read_tables(spark, folder):
    return [spark.read.parquet(str(folder / name)) for name in TABLES]


def select(spark, root, artifacts, *, verify_only=False):
    identity = rule_identity()
    folder = rule_folder(artifacts)
    # Nothing at or after the validation end reaches an aggregation in this step.
    flagged = flagged_trips(spark, root, SPLITS["validation"][1]).persist(
        StorageLevel.DISK_ONLY
    )
    counts = {
        name: exclusions(flagged.where(in_window("pickup_time", SPLITS[name])))
        for name in ("train", "validation")
    }
    trips = add_keys(eligible_rows(flagged)).persist(StorageLevel.DISK_ONLY)
    training = trips.where(in_window("pickup_time", SPLITS["train"]))
    validation = trips.where(in_window("pickup_time", SPLITS["validation"]))

    def produce(stage):
        routes, buckets, overall = fit_medians(training)
        routes.coalesce(1).sortWithinPartitions(*ROUTE).write.parquet(
            str(stage / "route-medians")
        )
        buckets.coalesce(1).sortWithinPartitions(*BUCKET).write.parquet(
            str(stage / "bucket-medians")
        )
        (stage / "overall").mkdir()
        (stage / "overall" / "median.json").write_text(
            json.dumps({"overall_training_median_usd": overall}) + "\n",
            encoding="utf-8",
        )
        return [*TABLES, "overall"]

    def rebuild(location):
        routes, buckets = read_tables(spark, location)
        overall = json.loads(
            (location / "overall" / "median.json").read_text(encoding="utf-8")
        )["overall_training_median_usd"]
        route_facts = routes.agg(
            F.count("*").alias("keys"), F.sum("route_rows").alias("rows")
        ).first()
        bucket_facts = buckets.agg(
            F.count("*").alias("keys"), F.sum("bucket_rows").alias("rows")
        ).first()
        require(
            route_facts.rows == bucket_facts.rows == counts["train"]["eligible_rows"]
            and routes.select(*ROUTE).distinct().count() == route_facts["keys"]
            and buckets.select(*BUCKET).distinct().count() == bucket_facts["keys"],
            "Median tables do not cover the training trips once each",
        )
        joined = attach(validation, routes, buckets, overall)
        result = evaluate(joined, MIN_BUCKET_SIZES)
        require(
            result["rows"] == counts["validation"]["eligible_rows"],
            "Validation rows differ from the eligible count",
        )
        best = select_minimum(result["time_bucket_rule"])
        plain = result["plain_route_median"]["mae_usd"]
        return {
            "report_version": 1,
            "identity": identity,
            "eligibility": counts,
            "overall_training_median_usd": overall,
            "route_keys": route_facts["keys"],
            "bucket_keys": bucket_facts["keys"],
            "validation": result,
            "frozen_minimum_bucket_rows": best["minimum_bucket_rows"],
            "frozen_rule_validation": best,
            "validation_by_source": by_source(joined, best["minimum_bucket_rows"]),
            "recommendation": "time_bucket_rule"
            if best["mae_usd"] < plain
            else "plain_route_median",
            "recommendation_basis": "validation MAE only",
            "inventory": inventory(location, [*TABLES, "overall"]),
        }

    status, report = publish(
        folder, "rule.json", produce, rebuild, verify_only=verify_only
    )
    return {"status": status, "report_path": str(folder / "rule.json"), **report}


def score(spark, root, artifacts, *, verify_only=False):
    folder = rule_folder(artifacts)
    marker = folder / "rule.json"
    require(marker.is_file(), f"Select first; no frozen rule at {marker}")
    rule = json.loads(marker.read_text(encoding="utf-8"))
    require(
        rule["identity"] == rule_identity()
        and rule["inventory"] == inventory(folder, [*TABLES, "overall"]),
        "Frozen rule identity or median tables changed",
    )
    identity = {"rule_report_sha256": sha(marker), "code_sha256": sha(__file__)}
    output = artifacts / OUTPUT_ROOT / f"test-batch={identity_hash(identity)[:24]}"
    flagged = flagged_trips(spark, root, SPLITS["test"][1]).persist(
        StorageLevel.DISK_ONLY
    )
    counts = {
        name: exclusions(flagged.where(in_window("pickup_time", window)))
        for name, window in SPLITS.items()
    }
    require(
        all(counts[name] == rule["eligibility"][name] for name in rule["eligibility"]),
        "Train or validation eligibility changed since the rule was frozen",
    )
    test = add_keys(
        eligible_rows(flagged).where(in_window("pickup_time", SPLITS["test"]))
    ).persist(StorageLevel.DISK_ONLY)
    minimum = rule["frozen_minimum_bucket_rows"]

    def rebuild(_):
        routes, buckets = read_tables(spark, folder)
        joined = attach(test, routes, buckets, rule["overall_training_median_usd"])
        result = evaluate(joined, [minimum])
        require(
            result["rows"] == counts["test"]["eligible_rows"],
            "Test rows differ from the eligible count",
        )
        return {
            "report_version": 1,
            "identity": identity,
            "target": "fare_amount (pre-trip metered fare, USD)",
            "requested_time_proxy": "Recorded tpep_pickup_datetime",
            "rule_report": marker.relative_to(artifacts).as_posix(),
            "rule_frozen_utc": rule["created_utc"],
            "frozen_minimum_bucket_rows": minimum,
            "recommendation": rule["recommendation"],
            "eligibility": counts,
            "validation": {
                "rows": rule["validation"]["rows"],
                "plain_route_median": rule["validation"]["plain_route_median"],
                "time_bucket_rule": rule["frozen_rule_validation"],
                "by_source": rule["validation_by_source"],
            },
            "test": {
                "rows": result["rows"],
                "plain_route_median": result["plain_route_median"],
                "time_bucket_rule": result["time_bucket_rule"][0],
                "by_source": by_source(joined, minimum),
            },
        }

    status, report = publish(
        output, "metrics.json", lambda stage: [], rebuild, verify_only=verify_only
    )
    return {"status": status, "report_path": str(output / "metrics.json"), **report}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=("select", "score"))
    parser.add_argument("--data-root", type=Path, default=Path("/app/data"))
    parser.add_argument("--artifacts-root", type=Path, default=Path("/app/artifacts"))
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args(argv)
    try:
        spark = create_spark_session(f"fare-time-median-{args.step}")
        try:
            spark.sparkContext.setLogLevel("WARN")
            spark.conf.set("spark.sql.shuffle.partitions", "16")
            step = select if args.step == "select" else score
            result = step(
                spark,
                args.data_root.resolve(),
                args.artifacts_root.resolve(),
                verify_only=args.verify_only,
            )
        finally:
            spark.stop()
        result = {k: v for k, v in result.items() if k not in {"inventory", "identity"}}
        print(json.dumps(result, indent=2, allow_nan=False))
    except Exception:
        logging.exception("Fare time-median step %s failed", args.step)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
