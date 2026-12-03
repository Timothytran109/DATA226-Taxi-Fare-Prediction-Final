"""Fit and evaluate one January 2024 Spark MLlib fare estimator."""

import argparse
import hashlib
import json
import logging
import math
from pathlib import Path

import pyspark
from pyspark import StorageLevel
from pyspark.ml import Pipeline, PipelineModel
from pyspark.ml.feature import OneHotEncoder, StringIndexer, VectorAssembler
from pyspark.ml.regression import LinearRegression
from pyspark.sql import DataFrame
from pyspark.sql import functions as F

from taxi_intelligence.common.timestamps import ntz_literal
from taxi_intelligence.ingestion.inspect import create_spark_session
from taxi_intelligence.models import fare_baseline

PRIOR_TEST_ROWS = 691_246
PRIOR_TEST_MAE_USD = 2.988688
DEFAULT_ARTIFACT_DIR = Path("/app/artifacts/fare-model/january-2024")
ZONE_CATEGORIES = ["pickup_zone_category", "dropoff_zone_category"]
ZONE_INDEXES = ["pickup_zone_index", "dropoff_zone_index"]
ZONE_VECTORS = ["pickup_zone_vector", "dropoff_zone_vector"]
CALENDAR_FEATURES = [
    "pickup_day_of_week",
    "pickup_hour",
    "pickup_day_of_month",
]
ASSEMBLED_FEATURES = [*ZONE_VECTORS, *CALENDAR_FEATURES]
OCCURRENCE_COLUMNS = [
    "pickup_time",
    "pickup_zone_id",
    "dropoff_zone_id",
    "pickup_zone_category",
    "dropoff_zone_category",
    *CALENDAR_FEATURES,
    "fare_amount",
]
REGRESSION_PARAMETERS = {
    "maxIter": 30,
    "regParam": 0.1,
    "elasticNetParam": 0.0,
    "standardization": True,
}


def _sha256_file(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def prepare_eligible_rows(
    accepted: DataFrame,
    geographic_zone_ids: list[int],
    expected_input_rows: int | None = None,
) -> tuple[DataFrame, dict]:
    pickup = F.col("tpep_pickup_datetime")
    dropoff_zone = F.col("DOLocationID")
    fare = F.col("fare_amount").cast("double")
    geographic_dropoff = F.coalesce(
        dropoff_zone.isin(*geographic_zone_ids),
        F.lit(False),
    )
    invalid_fare = (
        fare.isNull()
        | F.isnan(fare)
        | (F.abs(fare) == F.lit(float("inf")))
        | (fare <= 0)
    )
    in_january = (pickup >= ntz_literal(fare_baseline.START)) & (
        pickup < ntz_literal(fare_baseline.END)
    )
    counts = (
        accepted.agg(
            F.count("*").alias("input_rows"),
            F.count(F.when(~geographic_dropoff, 1)).alias(
                "dropoff_not_geographic_rows"
            ),
            F.count(F.when(invalid_fare, 1)).alias("fare_not_finite_positive_rows"),
            F.count(F.when(~geographic_dropoff & invalid_fare, 1)).alias(
                "both_rules_rows"
            ),
            F.count(F.when(pickup.isNull() | ~in_january, 1)).alias(
                "pickup_outside_january_rows"
            ),
        )
        .first()
        .asDict()
    )
    if expected_input_rows is not None and counts["input_rows"] != expected_input_rows:
        raise ValueError(
            "Accepted row count differs from the January report: "
            f"{counts['input_rows']} != {expected_input_rows}"
        )
    if counts["pickup_outside_january_rows"]:
        raise ValueError("Accepted January input contains pickups outside January")

    counts["excluded_rows"] = (
        counts["dropoff_not_geographic_rows"]
        + counts["fare_not_finite_positive_rows"]
        - counts["both_rules_rows"]
    )
    counts["eligible_rows"] = counts["input_rows"] - counts["excluded_rows"]
    eligible = accepted.where(geographic_dropoff & ~invalid_fare).select(
        pickup.alias("pickup_time"),
        F.col("PULocationID").cast("int").alias("pickup_zone_id"),
        dropoff_zone.cast("int").alias("dropoff_zone_id"),
        fare.alias("fare_amount"),
    )
    return eligible, counts


def make_model_pipeline() -> Pipeline:
    indexers = [
        StringIndexer(
            inputCol=input_col,
            outputCol=index_col,
            handleInvalid="keep",
        )
        for input_col, index_col in zip(ZONE_CATEGORIES, ZONE_INDEXES, strict=True)
    ]
    encoder = OneHotEncoder(
        inputCols=ZONE_INDEXES,
        outputCols=ZONE_VECTORS,
        handleInvalid="keep",
        dropLast=False,
    )
    assembler = VectorAssembler(
        inputCols=ASSEMBLED_FEATURES,
        outputCol="features",
        handleInvalid="error",
    )
    regression = LinearRegression(
        featuresCol="features",
        labelCol="fare_amount",
        predictionCol="model_prediction",
        **REGRESSION_PARAMETERS,
    )
    return Pipeline(stages=[*indexers, encoder, assembler, regression])


def _assert_same_occurrences(source: DataFrame, scored: DataFrame) -> None:
    before = source.select(*OCCURRENCE_COLUMNS)
    after = scored.select(*OCCURRENCE_COLUMNS)
    if (
        before.exceptAll(after).limit(1).count()
        or after.exceptAll(before).limit(1).count()
    ):
        raise ValueError("Estimator scoring changed eligible trip occurrences")


def score_estimators(
    evaluation: DataFrame,
    pipeline_model: PipelineModel,
    route_medians: DataFrame,
    overall_median: float,
) -> dict:
    input_rows = evaluation.count()
    transformed = pipeline_model.transform(evaluation).persist(StorageLevel.DISK_ONLY)
    joined = None
    try:
        joined = transformed.join(
            route_medians,
            ["pickup_zone_id", "dropoff_zone_id"],
            "left",
        ).persist(StorageLevel.DISK_ONLY)
        _assert_same_occurrences(evaluation, joined)
        route_median = F.col("route_median_usd")
        paired = joined.withColumn(
            "baseline_prediction",
            F.coalesce(route_median, F.lit(overall_median)),
        )
        model_prediction = F.col("model_prediction")
        invalid_model_prediction = (
            model_prediction.isNull()
            | F.isnan(model_prediction)
            | (F.abs(model_prediction) == F.lit(float("inf")))
        )
        totals = (
            paired.agg(
                F.count("*").alias("scored_rows"),
                F.count(F.when(invalid_model_prediction, 1)).alias(
                    "invalid_model_predictions"
                ),
                F.count(F.when(route_median.isNull(), 1)).alias(
                    "baseline_fallback_rows"
                ),
                F.avg(F.abs(F.col("fare_amount") - F.col("baseline_prediction"))).alias(
                    "baseline_mae_usd"
                ),
                F.avg(F.abs(F.col("fare_amount") - model_prediction)).alias(
                    "model_mae_usd"
                ),
            )
            .first()
            .asDict()
        )
        if totals["scored_rows"] != input_rows:
            raise ValueError(
                f"Estimator join changed rows: {input_rows} input, "
                f"{totals['scored_rows']} scored"
            )
        if totals["invalid_model_predictions"]:
            raise ValueError(
                f"Model produced {totals['invalid_model_predictions']} invalid "
                "predictions"
            )
        baseline_mae = float(totals["baseline_mae_usd"])
        model_mae = float(totals["model_mae_usd"])
        return {
            "eligible_rows": input_rows,
            "baseline_scored_rows": totals["scored_rows"],
            "model_scored_rows": totals["scored_rows"],
            "same_trip_occurrences_verified": True,
            "baseline_mae_usd": baseline_mae,
            "model_mae_usd": model_mae,
            "model_minus_baseline_mae_usd": model_mae - baseline_mae,
            "baseline_fallback_rows": totals["baseline_fallback_rows"],
        }
    finally:
        if joined is not None:
            joined.unpersist()
        transformed.unpersist()


def _training_category_counts(pipeline_model: PipelineModel) -> dict:
    return {
        "pickup_zone": len(pipeline_model.stages[0].labels),
        "dropoff_zone": len(pipeline_model.stages[1].labels),
    }


def evaluate_january_fare_model(
    accepted: DataFrame,
    geographic_zone_ids: list[int],
    expected_input_rows: int | None = None,
    prior_baseline_report: dict | None = None,
) -> tuple[dict, PipelineModel]:
    eligible, eligibility = prepare_eligible_rows(
        accepted,
        geographic_zone_ids,
        expected_input_rows,
    )
    eligible = eligible.withColumn(
        "pickup_zone_category", F.col("pickup_zone_id").cast("string")
    ).withColumn("dropoff_zone_category", F.col("dropoff_zone_id").cast("string"))
    pickup_time = F.col("pickup_time")
    eligible = (
        eligible.withColumn(
            "pickup_day_of_week",
            F.dayofweek(pickup_time).cast("double"),
        )
        .withColumn("pickup_hour", F.hour(pickup_time).cast("double"))
        .withColumn(
            "pickup_day_of_month",
            F.dayofmonth(pickup_time).cast("double"),
        )
        .persist(StorageLevel.DISK_ONLY)
    )
    route_medians = None
    training = None
    try:
        splits = {
            name: eligible.where(
                fare_baseline.split_condition(F.col("pickup_time"), name)
            )
            for name in fare_baseline.SPLITS
        }
        split_rows = {name: split.count() for name, split in splits.items()}
        if sum(split_rows.values()) != eligibility["eligible_rows"]:
            raise ValueError("Eligible January rows did not reconcile across splits")
        training = splits["train"].persist(StorageLevel.DISK_ONLY)
        if not split_rows["train"]:
            raise ValueError("January fare training split is empty")

        model_pipeline = make_model_pipeline().fit(training)
        route_medians = (
            training.groupBy("pickup_zone_id", "dropoff_zone_id")
            .agg(
                F.percentile_approx(
                    "fare_amount",
                    0.5,
                    fare_baseline.MEDIAN_ACCURACY,
                ).alias("route_median_usd")
            )
            .persist(StorageLevel.DISK_ONLY)
        )
        overall_median = training.agg(
            F.percentile_approx(
                "fare_amount",
                0.5,
                fare_baseline.MEDIAN_ACCURACY,
            ).alias("overall_median_usd")
        ).first()["overall_median_usd"]
        if overall_median is None:
            raise ValueError("January fare training median is unavailable")

        evaluation = {
            name: score_estimators(
                splits[name],
                model_pipeline,
                route_medians,
                overall_median,
            )
            for name in ("validation", "test")
        }
        validation = evaluation["validation"]
        recommended = (
            "spark_linear_regression"
            if validation["model_mae_usd"] < validation["baseline_mae_usd"]
            else "route_median"
        )
        test = evaluation["test"]
        crosscheck = {
            "task_reference_test_scored_rows": PRIOR_TEST_ROWS,
            "task_reference_test_mae_usd_rounded": PRIOR_TEST_MAE_USD,
            "paired_baseline_test_scored_rows": test["baseline_scored_rows"],
            "paired_baseline_test_mae_usd": test["baseline_mae_usd"],
            "matches_task_reference": (
                test["baseline_scored_rows"] == PRIOR_TEST_ROWS
                and round(test["baseline_mae_usd"], 6) == PRIOR_TEST_MAE_USD
            ),
        }
        if prior_baseline_report is not None:
            previous_test = prior_baseline_report["evaluation"]["test"]
            crosscheck["prior_report_test_scored_rows"] = previous_test["scored_rows"]
            crosscheck["prior_report_test_mae_usd"] = previous_test["mae_usd"]
            crosscheck["matches_prior_report"] = previous_test["scored_rows"] == test[
                "baseline_scored_rows"
            ] and math.isclose(
                previous_test["mae_usd"],
                test["baseline_mae_usd"],
                rel_tol=0.0,
                abs_tol=1e-10,
            )
        result = {
            "target": "fare_amount (USD)",
            "requested_time_proxy": (
                "Recorded tpep_pickup_datetime; used only for the chronological "
                "split and calendar features."
            ),
            "features": {
                "categorical": ["pickup_zone_id", "dropoff_zone_id"],
                "calendar": CALENDAR_FEATURES,
                "excluded": [
                    "trip_distance",
                    "duration",
                    "payment fields",
                    "other post-trip fields",
                ],
            },
            "preprocessing": {
                "fit_on": "Jan 1–21 training rows only",
                "zone_indexer_handle_invalid": "keep",
                "one_hot_encoder_handle_invalid": "keep",
                "one_hot_encoder_drop_last": False,
                "training_zone_category_counts": _training_category_counts(
                    model_pipeline
                ),
            },
            "regression": {
                "estimator": "Spark MLlib LinearRegression",
                "parameters": REGRESSION_PARAMETERS,
            },
            "median_baseline": {
                "method": "Spark percentile_approx (approximate)",
                "accuracy": fare_baseline.MEDIAN_ACCURACY,
                "route_count": route_medians.count(),
                "overall_training_median_usd": float(overall_median),
            },
            "eligibility": eligibility,
            "split_rows": split_rows,
            "validation": {
                "baseline_mae_usd": validation["baseline_mae_usd"],
                "model_mae_usd": validation["model_mae_usd"],
                "baseline_scored_rows": validation["baseline_scored_rows"],
                "model_scored_rows": validation["model_scored_rows"],
                "baseline_fallback_rows": validation["baseline_fallback_rows"],
                "same_trip_occurrences_verified": validation[
                    "same_trip_occurrences_verified"
                ],
                "recommendation": recommended,
            },
            "test": {
                "baseline_mae_usd": test["baseline_mae_usd"],
                "model_mae_usd": test["model_mae_usd"],
                "model_minus_baseline_mae_usd": test["model_minus_baseline_mae_usd"],
                "baseline_scored_rows": test["baseline_scored_rows"],
                "model_scored_rows": test["model_scored_rows"],
                "baseline_fallback_rows": test["baseline_fallback_rows"],
                "same_trip_occurrences_verified": test[
                    "same_trip_occurrences_verified"
                ],
            },
            "baseline_crosscheck": crosscheck,
            "pipeline_model": model_pipeline,
        }
        return result, model_pipeline
    finally:
        if route_medians is not None:
            route_medians.unpersist()
        if training is not None:
            training.unpersist()
        eligible.unpersist()


def load_prior_baseline_report(data_root: Path, input_report: dict) -> dict | None:
    path = data_root / fare_baseline.OUTPUT_REPORT
    if not path.is_file():
        return None
    report = json.loads(path.read_text(encoding="utf-8"))
    if (
        report["input"]["batch_report"] != fare_baseline.PINNED_REPORT.as_posix()
        or report["input"]["validation_run_id"] != input_report["run_id"]
    ):
        raise ValueError(
            f"Prior fare baseline report does not match this input: {path}"
        )
    return report


def run(
    data_root: Path = Path("/app/data"),
    artifact_dir: Path = DEFAULT_ARTIFACT_DIR,
) -> dict:
    root = data_root.resolve()
    output_dir = artifact_dir.resolve()
    spark = create_spark_session("january-fare-model")
    try:
        spark.sparkContext.setLogLevel("WARN")
        spark.conf.set("spark.sql.shuffle.partitions", "8")
        accepted, geographic_zone_ids, source_report, zone_facts = (
            fare_baseline.load_january_input(spark, root)
        )
        prior_report = load_prior_baseline_report(root, source_report)
        result, model_pipeline = evaluate_january_fare_model(
            accepted,
            geographic_zone_ids,
            expected_input_rows=source_report["counts"]["accepted"],
            prior_baseline_report=prior_report,
        )
        result["input"] = {
            "batch_report": fare_baseline.PINNED_REPORT.as_posix(),
            "accepted_parquet": (fare_baseline.PINNED_BATCH / "accepted").as_posix(),
            "validation_run_id": source_report["run_id"],
            "accepted_rows": source_report["counts"]["accepted"],
            "zone_lookup": fare_baseline.ZONE_LOOKUP.as_posix(),
            "zone_lookup_sha256": zone_facts["sha256"],
            "geographic_zone_count": zone_facts["geographic_rows"],
        }
        result["environment"] = {
            "pyspark_version": pyspark.__version__,
            "spark_version": spark.version,
            "master": spark.sparkContext.master,
        }
        result["artifacts"] = {
            "pipeline_model": str(output_dir / "pipeline-model"),
            "report": str(output_dir / "report.json"),
            "model_code_sha256": _sha256_file(Path(__file__)),
        }
        output_dir.mkdir(parents=True, exist_ok=True)
        model_pipeline.write().overwrite().save(str(output_dir / "pipeline-model"))
        report_result = {
            key: value for key, value in result.items() if key != "pipeline_model"
        }
        (output_dir / "report.json").write_text(
            json.dumps(report_result, indent=2, allow_nan=False) + "\n",
            encoding="utf-8",
        )
        return report_result
    finally:
        spark.stop()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, default=Path("/app/data"))
    parser.add_argument(
        "--artifact-dir",
        type=Path,
        default=DEFAULT_ARTIFACT_DIR,
    )
    args = parser.parse_args()
    try:
        print(
            json.dumps(
                run(args.data_root, args.artifact_dir), indent=2, allow_nan=False
            )
        )
    except Exception:
        logging.exception("January fare model evaluation failed")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
