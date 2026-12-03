"""Train the demand and fare models on the full 14-month dataset (~6.4 GB).

Reads the raw NYC TLC Yellow Taxi monthly Parquet files directly (one file per
month, January 2023 to February 2024), applies the project's pickup
eligibility rules in Spark, and trains both prediction tasks:

* **Fare** (USD per trip): route-median baseline, route + hour-of-day median,
  and the existing Spark MLlib ``LinearRegression`` pipeline from
  ``fare_model.py`` (one-hot pickup/drop-off zones + calendar features).
* **Demand** (next-hour pickups per taxi zone): weekly and previous-hour
  baselines, Spark MLlib ``LinearRegression`` and ``GBTRegressor`` on a
  complete zone-hour grid with lag features.

Chronological split, no leakage: **train on all of 2023, validate on January
2024, test on February 2024.** Lag features only look backwards in time and
the zone/hour profile feature is computed from the training window only.

Raw files are expected at ``<data-root>/tlc/yellow/yellow_tripdata_YYYY-MM.parquet``.
Each month is read separately and its columns are normalised, because the
January 2023 file stores zone IDs as int64 while later files use int32.

Run in the pipeline container (MLlib needs NumPy, installed at runtime)::

    python -m taxi_intelligence.models.fullspan_train
"""

from __future__ import annotations

import argparse
import glob
import json
import logging
import os
import re
import time
from datetime import datetime
from functools import reduce
from pathlib import Path

import pyspark
from pyspark import StorageLevel
from pyspark.ml import Pipeline
from pyspark.ml.feature import OneHotEncoder, VectorAssembler
from pyspark.ml.regression import GBTRegressor, LinearRegression
from pyspark.sql import DataFrame, SparkSession, Window
from pyspark.sql import functions as F

from taxi_intelligence.models import fare_model
from taxi_intelligence.processing.zones import read_lookup

RAW_GLOB = "tlc/yellow/yellow_tripdata_*.parquet"
FILE_MONTH = re.compile(r"yellow_tripdata_(\d{4})-(\d{2})\.parquet$")
ZONE_LOOKUP = Path("reference/taxi_zones/taxi_zone_lookup.csv")
ZONE_CONTRACT = Path("configs/contracts/yellow-january-v1.json")
CLEAN_DIR = Path("fullspan/clean_trips")
DEFAULT_OUTPUT = Path("artifacts/fullspan-2023")

# Chronological split: past -> future.
TRAIN = (datetime(2023, 1, 1), datetime(2024, 1, 1))
VALIDATION = (datetime(2024, 1, 1), datetime(2024, 2, 1))
TEST = (datetime(2024, 2, 1), datetime(2024, 3, 1))

DEMAND_LAGS = {"lag_1h": 1, "lag_24h": 24, "lag_168h": 168}
DEMAND_FEATURES = [*DEMAND_LAGS, "hour_of_day", "day_of_week", "zone_hour_mean"]
DEMAND_LINEAR_PARAMS = {"maxIter": 50, "regParam": 0.01, "elasticNetParam": 0.0}
GBT_PARAMS = {"maxIter": 40, "maxDepth": 6, "stepSize": 0.1, "seed": 42}
MEDIAN_ACCURACY = 1000
EPOCH_DAY_OFFSET = 4  # 1970-01-01 was a Thursday; (days + 4) % 7 -> 0 = Sunday


# --------------------------------------------------------------------------- #
# Small pure helpers (unit tested without Spark)
# --------------------------------------------------------------------------- #
def month_of(path: str) -> str:
    match = FILE_MONTH.search(path)
    if not match:
        raise ValueError(f"Not a monthly TLC Yellow file name: {path}")
    return f"{match.group(1)}-{match.group(2)}"


def month_window(month: str) -> tuple[datetime, datetime]:
    year, number = map(int, month.split("-"))
    start = datetime(year, number, 1)
    end = datetime(year + (number == 12), number % 12 + 1, 1)
    return start, end


def epoch_hour(moment: datetime) -> int:
    """Hours since 1970-01-01 00:00, treating the wall clock as UTC (session UTC)."""
    return int((moment - datetime(1970, 1, 1)).total_seconds() // 3600)


def check_contiguous(months: list[str]) -> None:
    for previous, current in zip(months, months[1:], strict=False):
        if month_window(previous)[1] != month_window(current)[0]:
            raise ValueError(f"Months must be contiguous; gap between {previous} and {current}")


# --------------------------------------------------------------------------- #
# Spark
# --------------------------------------------------------------------------- #
def spark_session(app_name: str) -> SparkSession:
    return (
        SparkSession.builder.master(os.environ.get("SPARK_MASTER", "local[2]"))
        .appName(app_name)
        .config("spark.driver.memory", os.environ.get("SPARK_DRIVER_MEMORY", "2g"))
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.parquet.inferTimestampNTZ.enabled", "true")
        .config("spark.sql.parquet.aggregatePushdown", "false")
        .config("spark.sql.shuffle.partitions", os.environ.get("SPARK_SHUFFLE_PARTITIONS", "16"))
        .config("spark.ui.enabled", "false")
        .config("spark.driver.host", "127.0.0.1")
        .getOrCreate()
    )


def _ntz(moment: datetime):
    # Build from a string: a Python datetime literal is converted with the
    # *process* timezone, which shifts boundaries on non-UTC machines.
    return F.lit(moment.strftime("%Y-%m-%d %H:%M:%S")).cast("timestamp_ntz")


def _in(column, window: tuple[datetime, datetime]):
    return (column >= _ntz(window[0])) & (column < _ntz(window[1]))


def load_and_clean(spark, files: list[str], geo_ids: list[int], clean_dir: Path) -> DataFrame:
    """Normalise each month, flag ineligible pickups, keep every row, write once."""
    frames = []
    for path in files:
        month = month_of(path)
        start, end = month_window(month)
        pickup = F.col("pickup_time")
        frame = spark.read.parquet(path).select(
            F.col("tpep_pickup_datetime").cast("timestamp_ntz").alias("pickup_time"),
            F.col("PULocationID").cast("int").alias("pu"),
            F.col("DOLocationID").cast("int").alias("do"),
            F.col("fare_amount").cast("double").alias("fare"),
        )
        rejection = (
            F.when(pickup.isNull(), "PICKUP_TIMESTAMP_MISSING")
            .when(~_in(pickup, (start, end)), "PICKUP_OUTSIDE_MONTH")
            .when(F.col("pu").isNull(), "PICKUP_ZONE_MISSING")
            .when(~F.col("pu").isin(*geo_ids), "PICKUP_ZONE_NON_GEOGRAPHIC")
        )
        frames.append(
            frame.withColumn("rejection", rejection).withColumn("source_month", F.lit(month))
        )
    reduce(DataFrame.unionByName, frames).write.mode("overwrite").partitionBy(
        "source_month"
    ).parquet(str(clean_dir))
    return spark.read.parquet(str(clean_dir))


def _metrics(df: DataFrame, label: str, predictions: list[str]) -> dict:
    aggs = []
    for name in predictions:
        error = F.col(label) - F.col(name)
        aggs += [F.avg(F.abs(error)).alias(f"{name}__mae"), F.sqrt(F.avg(error * error)).alias(f"{name}__rmse")]
    row = df.agg(F.count(F.lit(1)).alias("rows"), *aggs).first().asDict()
    out = {"rows": int(row.pop("rows"))}
    for key, value in row.items():
        name, metric = key.split("__")
        out.setdefault(name, {})[metric] = float(value)
    return out


# --------------------------------------------------------------------------- #
# Fare
# --------------------------------------------------------------------------- #
def train_fare(accepted: DataFrame, geo_ids: list[int], output: Path, lookup_sha: str) -> dict:
    pickup = F.col("pickup_time")
    fare = F.col("fare")
    rows = (
        accepted.where(
            F.col("do").isin(*geo_ids)
            & fare.isNotNull()
            & ~F.isnan(fare)
            & (F.abs(fare) != F.lit(float("inf")))
            & (fare > 0)
        )
        .select(
            pickup.alias("pickup_time"),
            F.col("pu").alias("pickup_zone_id"),
            F.col("do").alias("dropoff_zone_id"),
            fare.alias("fare_amount"),
        )
        .withColumn("pickup_zone_category", F.col("pickup_zone_id").cast("string"))
        .withColumn("dropoff_zone_category", F.col("dropoff_zone_id").cast("string"))
        .withColumn("pickup_day_of_week", F.dayofweek(pickup).cast("double"))
        .withColumn("pickup_hour", F.hour(pickup).cast("double"))
        .withColumn("pickup_day_of_month", F.dayofmonth(pickup).cast("double"))
    )
    train = rows.where(_in(pickup, TRAIN)).persist(StorageLevel.DISK_ONLY)
    validation = rows.where(_in(pickup, VALIDATION))
    test = rows.where(_in(pickup, TEST))

    keys = ["pickup_zone_id", "dropoff_zone_id"]
    route = train.groupBy(*keys).agg(
        F.percentile_approx("fare_amount", 0.5, MEDIAN_ACCURACY).alias("route_median")
    )
    overall = float(
        train.agg(F.percentile_approx("fare_amount", 0.5, MEDIAN_ACCURACY).alias("m")).first()["m"]
    )
    model = fare_model.make_model_pipeline().fit(train)

    def score(split: DataFrame) -> dict:
        scored = (
            model.transform(split)
            .join(route, keys, "left")
            .withColumn("route_median_pred", F.coalesce("route_median", F.lit(overall)))
            .withColumnRenamed("model_prediction", "linear_regression_pred")
        )
        return _metrics(
            scored,
            "fare_amount",
            ["route_median_pred", "linear_regression_pred"],
        )

    result = {
        "target": "fare_amount (USD per trip)",
        "eligibility": "accepted pickup, geographic drop-off zone, finite fare > 0",
        "train_rows": train.count(),
        "overall_training_median_usd": overall,
        "features": {
            "categorical": ["pickup_zone_id", "dropoff_zone_id"],
            "calendar": fare_model.CALENDAR_FEATURES,
        },
        "linear_regression_parameters": fare_model.REGRESSION_PARAMETERS,
        "validation": score(validation),
        "test": score(test),
    }

    fare_dir = output / "fare"
    fare_dir.mkdir(parents=True, exist_ok=True)
    model.write().overwrite().save(str(fare_dir / "linear-regression-model"))
    medians: dict[str, dict[str, float]] = {}
    for row in route.collect():
        if row["route_median"] is not None and float(row["route_median"]) > 0:
            medians.setdefault(str(row["pickup_zone_id"]), {})[str(row["dropoff_zone_id"])] = float(
                row["route_median"]
            )
    (fare_dir / "route-medians.json").write_text(
        json.dumps(
            {
                "artifact_version": 1,
                "estimator": "route_median",
                "target": "fare_amount",
                "currency": "USD",
                "median_method": "Spark percentile_approx (approximate)",
                "median_accuracy": MEDIAN_ACCURACY,
                "training": {
                    "pickup_time_start_inclusive": "2023-01-01",
                    "pickup_time_end_exclusive": "2024-01-01",
                },
                "source": {"zone_lookup_sha256": lookup_sha},
                "overall_training_median_usd": overall,
                "route_count": sum(len(v) for v in medians.values()),
                "route_medians_usd": medians,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    train.unpersist()
    return result


# --------------------------------------------------------------------------- #
# Demand
# --------------------------------------------------------------------------- #
def build_zone_hour_grid(spark, accepted: DataFrame, geo_ids: list[int], months: list[str]) -> DataFrame:
    """Complete zone x hour grid; a covered hour with no pickups is a true zero."""
    first_hour = epoch_hour(month_window(months[0])[0])
    end_hour = epoch_hour(month_window(months[-1])[1])
    counts = (
        accepted.select(
            F.col("pu").alias("zone_id"),
            F.expr("floor(unix_seconds(cast(pickup_time as timestamp)) / 3600)").cast("long").alias("hour_idx"),
        )
        .groupBy("zone_id", "hour_idx")
        .agg(F.count(F.lit(1)).cast("double").alias("pickups"))
    )
    zones = spark.createDataFrame([(z,) for z in geo_ids], "zone_id int")
    hours = spark.range(first_hour, end_hour).withColumnRenamed("id", "hour_idx")
    grid = zones.crossJoin(hours).join(counts, ["zone_id", "hour_idx"], "left").fillna(0.0, ["pickups"])
    window = Window.partitionBy("zone_id").orderBy("hour_idx")
    for name, lag in DEMAND_LAGS.items():
        grid = grid.withColumn(name, F.lag("pickups", lag).over(window))
    return (
        grid.withColumn("hour_of_day", (F.col("hour_idx") % 24).cast("int"))
        .withColumn("day_of_week", ((F.floor(F.col("hour_idx") / 24) + EPOCH_DAY_OFFSET) % 7).cast("int"))
        .withColumn("target_hour", F.timestamp_seconds(F.col("hour_idx") * 3600).cast("timestamp_ntz"))
    )


def train_demand(spark, accepted: DataFrame, geo_ids: list[int], months: list[str], output: Path) -> dict:
    grid = build_zone_hour_grid(spark, accepted, geo_ids, months).where(F.col("lag_168h").isNotNull())
    grid = grid.persist(StorageLevel.MEMORY_AND_DISK)

    def hours(window):
        return (F.col("hour_idx") >= epoch_hour(window[0])) & (F.col("hour_idx") < epoch_hour(window[1]))

    profile = (
        grid.where(hours(TRAIN))
        .groupBy("zone_id", "hour_of_day")
        .agg(F.avg("pickups").alias("zone_hour_mean"))
    )
    data = grid.join(profile, ["zone_id", "hour_of_day"], "left").fillna(0.0, ["zone_hour_mean"])
    train = data.where(hours(TRAIN)).persist(StorageLevel.MEMORY_AND_DISK)
    evaluate = data.where(hours((VALIDATION[0], TEST[1]))).persist(StorageLevel.MEMORY_AND_DISK)

    linear = Pipeline(
        stages=[
            OneHotEncoder(
                inputCols=["hour_of_day", "day_of_week"],
                outputCols=["hour_vec", "dow_vec"],
                dropLast=True,
            ),
            VectorAssembler(
                inputCols=[*DEMAND_LAGS, "zone_hour_mean", "hour_vec", "dow_vec"],
                outputCol="linear_features",
            ),
            LinearRegression(
                featuresCol="linear_features",
                labelCol="pickups",
                predictionCol="linear_raw",
                **DEMAND_LINEAR_PARAMS,
            ),
        ]
    ).fit(train)
    gbt = Pipeline(
        stages=[
            VectorAssembler(inputCols=DEMAND_FEATURES, outputCol="gbt_features"),
            GBTRegressor(
                featuresCol="gbt_features",
                labelCol="pickups",
                predictionCol="gbt_raw",
                **GBT_PARAMS,
            ),
        ]
    ).fit(train)

    scored = (
        gbt.transform(linear.transform(evaluate))
        .withColumn("weekly_baseline_pred", F.col("lag_168h"))
        .withColumn("previous_hour_pred", F.col("lag_1h"))
        .withColumn("linear_regression_pred", F.greatest(F.col("linear_raw"), F.lit(0.0)))
        .withColumn("gbt_pred", F.greatest(F.col("gbt_raw"), F.lit(0.0)))
        .select(
            "zone_id",
            "target_hour",
            "hour_idx",
            F.col("pickups").alias("actual_pickups"),
            "weekly_baseline_pred",
            "previous_hour_pred",
            "linear_regression_pred",
            "gbt_pred",
        )
        .persist(StorageLevel.MEMORY_AND_DISK)
    )
    names = ["weekly_baseline_pred", "previous_hour_pred", "linear_regression_pred", "gbt_pred"]
    importances = dict(
        zip(DEMAND_FEATURES, [float(v) for v in gbt.stages[-1].featureImportances.toArray()], strict=True)
    )
    result = {
        "target": "pickups in the target hour for one taxi zone (next-hour forecast)",
        "grid": "every geographic zone x every hour; covered hours with no pickups are zeros",
        "zones": len(geo_ids),
        "train_rows": train.count(),
        "features": DEMAND_FEATURES,
        "feature_notes": {
            "lag_1h/lag_24h/lag_168h": "pickups 1, 24 and 168 hours before the target hour",
            "zone_hour_mean": "mean pickups for the zone at that hour of day, training window only",
        },
        "linear_regression_parameters": DEMAND_LINEAR_PARAMS,
        "gbt_parameters": GBT_PARAMS,
        "gbt_feature_importances": importances,
        "validation": _metrics(scored.where(hours(VALIDATION)), "actual_pickups", names),
        "test": _metrics(scored.where(hours(TEST)), "actual_pickups", names),
    }

    demand_dir = output / "demand"
    demand_dir.mkdir(parents=True, exist_ok=True)
    linear.write().overwrite().save(str(demand_dir / "linear-regression-model"))
    gbt.write().overwrite().save(str(demand_dir / "gbt-model"))
    scored.drop("hour_idx").coalesce(2).write.mode("overwrite").parquet(str(demand_dir / "predictions"))
    for frame in (scored, evaluate, train, grid):
        frame.unpersist()
    return result


# --------------------------------------------------------------------------- #
# Orchestration
# --------------------------------------------------------------------------- #
def _file_facts(path: str) -> dict:
    entry = {"month": month_of(path), "file": Path(path).name, "on_disk_bytes": Path(path).stat().st_size}
    try:
        import pyarrow.parquet as pq
    except ImportError:  # pipeline image may lack pyarrow
        return entry
    table = pq.ParquetFile(path).read()
    entry["raw_rows"] = table.num_rows
    entry["uncompressed_bytes"] = table.nbytes
    return entry


def dataset_facts_isolated(files: list[str]) -> list[dict]:
    """Measure each file in a short-lived child process so its memory is freed."""
    import multiprocessing
    from concurrent.futures import ProcessPoolExecutor

    with ProcessPoolExecutor(max_workers=1, mp_context=multiprocessing.get_context("spawn")) as pool:
        return list(pool.map(_file_facts, files))


def run(data_root: Path, output: Path, reuse_clean: bool = False) -> dict:
    started = time.time()
    root = data_root.resolve()
    output = output if output.is_absolute() else root.parent / output
    files = sorted(glob.glob(str(root / RAW_GLOB)), key=month_of)
    if not files:
        raise FileNotFoundError(f"No raw files at {root / RAW_GLOB}")
    months = [month_of(f) for f in files]
    check_contiguous(months)

    contract = json.loads((root.parent / ZONE_CONTRACT).read_text(encoding="utf-8"))
    rows, zone_facts = read_lookup(root / ZONE_LOOKUP, contract)
    geo_ids = sorted(r["LocationID"] for r in rows if r["geographic"])
    files_facts = dataset_facts_isolated(files)

    spark = spark_session("fullspan-train")
    try:
        spark.sparkContext.setLogLevel("WARN")
        clean_dir = root / CLEAN_DIR
        existing = sorted(p.name.split("=", 1)[1] for p in clean_dir.glob("source_month=*"))
        if reuse_clean and (clean_dir / "_SUCCESS").is_file() and existing == months:
            logging.info("Reusing cleaned trips at %s", clean_dir)
            all_rows = spark.read.parquet(str(clean_dir))
        else:
            all_rows = load_and_clean(spark, files, geo_ids, clean_dir)
        status = {
            (r["source_month"], r["rejection"]): r["count"]
            for r in all_rows.groupBy("source_month", "rejection").count().collect()
        }
        for entry in files_facts:
            month = entry["month"]
            entry["spark_rows"] = sum(v for (m, _), v in status.items() if m == month)
            entry["accepted_rows"] = status.get((month, None), 0)
            entry["quarantined_rows"] = entry["spark_rows"] - entry["accepted_rows"]
        rejections: dict[str, int] = {}
        for (_, reason), value in status.items():
            if reason is not None:
                rejections[reason] = rejections.get(reason, 0) + value

        accepted = all_rows.where(F.col("rejection").isNull()).drop("rejection")
        output.mkdir(parents=True, exist_ok=True)
        fare_result = train_fare(accepted, geo_ids, output, zone_facts["sha256"])
        demand_result = train_demand(spark, accepted, geo_ids, months, output)

        def total(key):
            return sum(e.get(key, 0) for e in files_facts)

        report = {
            "report_version": 1,
            "created_utc": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
            "dataset": {
                "source": "NYC TLC Yellow Taxi trip records (monthly Parquet)",
                "months": months,
                "month_count": len(months),
                "raw_rows": total("spark_rows"),
                "accepted_rows": total("accepted_rows"),
                "quarantined_rows": total("quarantined_rows"),
                "rejections": rejections,
                "on_disk_bytes": total("on_disk_bytes"),
                "uncompressed_bytes": total("uncompressed_bytes") or None,
                "files": files_facts,
            },
            "split": {
                "train": "2023-01-01 to 2024-01-01 (all of 2023)",
                "validation": "2024-01-01 to 2024-02-01 (January 2024)",
                "test": "2024-02-01 to 2024-03-01 (February 2024)",
            },
            "fare": fare_result,
            "demand": demand_result,
            "runtime_seconds": round(time.time() - started, 1),
            "environment": {
                "pyspark_version": pyspark.__version__,
                "master": spark.sparkContext.master,
                "driver_memory": spark.conf.get("spark.driver.memory"),
            },
        }
        (output / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        return report
    finally:
        spark.stop()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, default=Path("/app/data"))
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--reuse-clean",
        action="store_true",
        help="Reuse <data-root>/fullspan/clean_trips if it already covers the same months",
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    try:
        report = run(args.data_root, args.output, reuse_clean=args.reuse_clean)
    except Exception:
        logging.exception("Full-span training failed")
        return 1
    summary = {k: report[k] for k in ("split", "runtime_seconds")}
    summary["dataset"] = {k: v for k, v in report["dataset"].items() if k != "files"}
    summary["fare_test"] = report["fare"]["test"]
    summary["demand_test"] = report["demand"]["test"]
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
