"""Train, freeze and score the January 2024 hourly demand model.

Delayed history and the incomplete-history flag in the scored slices are simulated.
"""

import argparse
import json
import logging
import os
import tempfile
from datetime import UTC, datetime
from functools import reduce
from pathlib import Path

import numpy
import pyspark
from pyspark.ml import Pipeline, PipelineModel
from pyspark.ml.feature import OneHotEncoder, SQLTransformer, VectorAssembler
from pyspark.ml.regression import LinearRegression
from pyspark.sql import functions as F

from taxi_intelligence.features import delay_simulation, zone_hourly
from taxi_intelligence.ingestion.acquire import publish_no_replace
from taxi_intelligence.ingestion.inspect import create_spark_session
from taxi_intelligence.models.demand import baseline
from taxi_intelligence.processing.batch import sha
from taxi_intelligence.experiments import mlflow_logging

BASELINE_BATCH = baseline.OUTPUT_ROOT / "batch=1bcc19788217afd23a681fad"
BASELINE_REPORT_SHA = "a065c16b31d9a49a3a653e0acdf6044e8b122a66e9a212d9dda73b410cffc4b6"
DELAY_BATCH = delay_simulation.OUTPUT_ROOT / "batch=d68438c84a988999363ebfa0"
DELAY_REPORT_SHA = "1565c825997446b1a95a5f66adf65675666c7fd32e92f02c4ce53809ef62b5b6"
MODEL_ROOT = Path("demand-model/yellow/year=2024/month=01/v1")  # under artifacts
SCORE_ROOT = Path("demand/model-scores/yellow/year=2024/month=01/v1")  # under data

# Training starts after the first week, which only supplies weekly lags.
TRAIN = (datetime(2024, 1, 8), datetime(2024, 1, 22))
VALIDATION = baseline.SPLITS["validation"]
TEST = baseline.SPLITS["test"]
SCENARIOS = delay_simulation.SCENARIOS
TREATMENTS = ("spread", "concentrated")

# (count column, coverage column, hours before the target), named as in scoring/.
HISTORY = (
    ("observed_previous_hour_pickup_count", "previous_hour_coverage_status", 1),
    ("restored_two_hours_ago_pickup_count", "two_hours_ago_coverage_status", 2),
    ("weekly_lag_pickup_count", "weekly_lag_coverage_status", 168),
)
HISTORY_COLUMNS = [name for count, status, _ in HISTORY for name in (count, status)]
# The only columns handed to the pipeline, besides pass-through keys.
INPUT_COLUMNS = ["target_hour", *HISTORY_COLUMNS]
COUNT_FEATURES = ("previous_hour_count", "two_hours_ago_count", "weekly_lag_count")
FEATURES = [
    {"name": "hour_of_day", "from": "hour(target_hour), 0-23", "encoding": "one-hot"},
    {
        "name": "day_of_week",
        "from": "weekday(target_hour), 0=Monday",
        "encoding": "one-hot",
    },
    *[
        {"name": name, "from": f"{count} where {status} is covered", "encoding": "raw"}
        for name, (count, status, _) in zip(COUNT_FEATURES, HISTORY, strict=True)
    ],
]
PARAMS = {
    "regressor": "LinearRegression",
    "loss": "squaredError",
    "regParam": 0.0,
    "elasticNetParam": 0.0,
    "fitIntercept": True,
    "solver": "auto",
    "maxIter": 100,
    "tol": 1e-6,
    "output": "greatest(raw_prediction, 0)",
}
POLICIES = {
    "complete": "complete_prediction",
    "spread": "spread_prediction",
    "concentrated": "concentrated_prediction",
    "weekly_baseline": "weekly_prediction",
    "spread_with_fallback": "spread_fallback_prediction",
    "concentrated_with_fallback": "concentrated_fallback_prediction",
}
EXCLUSIONS = ("target_unavailable", "weekly_unavailable", "model_history_unavailable")
SHUFFLE_PARTITIONS = 8


def _ntz(value):
    return F.lit(value.isoformat()).cast("timestamp_ntz")


def in_window(column, window):
    return (F.col(column) >= _ntz(window[0])) & (F.col(column) < _ntz(window[1]))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique_keys(frame, keys, label):
    duplicated = frame.groupBy(*keys).count().where("count > 1").limit(1).count()
    require(not duplicated, f"Duplicate keys in {label}: {keys}")


def same_rows(left, right):
    return not (
        left.exceptAll(right).limit(1).count() or right.exceptAll(left).limit(1).count()
    )


def offline_features(hourly):
    """One row per zone-hour with the target and the three scoring history counts."""
    unique_keys(hourly, ["zone_id", "pickup_hour"], "hourly input")
    frame = hourly.select(
        "zone_id",
        F.col("pickup_hour").alias("issue_hour"),
        F.col("pickup_hour").alias("target_hour"),
        F.col("pickup_count").alias("target_pickup_count"),
        F.col("coverage_status").alias("target_coverage_status"),
    )
    for count, status, hours in HISTORY:
        source = hourly.select(
            "zone_id",
            (F.col("pickup_hour") + F.expr(f"INTERVAL {hours} HOURS")).alias(
                "target_hour"
            ),
            F.col("pickup_count").alias(count),
            F.col("coverage_status").alias(status),
        )
        # An absent lag row is missing history, never a zero count.
        frame = frame.join(source, ["zone_id", "target_hour"], "left").withColumn(
            status, F.coalesce(F.col(status), F.lit("missing"))
        )
    require(frame.count() == hourly.count(), "Lag joins changed the zone-hour rows")
    return frame


def history_ready():
    return reduce(
        lambda left, right: left & right,
        [
            F.coalesce(F.col(status) == "covered", F.lit(False))
            & F.col(count).isNotNull()
            for count, status, _ in HISTORY
        ],
    )


def target_ready():
    return F.coalesce(F.col("target_coverage_status") == "covered", F.lit(False)) & (
        F.col("target_pickup_count").isNotNull()
    )


def build_pipeline():
    counts = ", ".join(
        f"CAST(CASE WHEN {status} = 'covered' THEN {count} END AS DOUBLE) AS {name}"
        for name, (count, status, _) in zip(COUNT_FEATURES, HISTORY, strict=True)
    )
    return Pipeline(
        stages=[
            SQLTransformer(
                statement="SELECT *, hour(target_hour) AS hour_of_day, "
                f"weekday(target_hour) AS day_of_week, {counts} FROM __THIS__"
            ),
            OneHotEncoder(
                inputCols=["hour_of_day", "day_of_week"],
                outputCols=["hour_vector", "day_vector"],
            ),
            VectorAssembler(
                inputCols=["hour_vector", "day_vector", *COUNT_FEATURES],
                outputCol="features",
                handleInvalid="error",
            ),
            LinearRegression(
                featuresCol="features",
                labelCol="label",
                predictionCol="raw_prediction",
                **{
                    key: value
                    for key, value in PARAMS.items()
                    if key not in {"regressor", "output"}
                },
            ),
            SQLTransformer(
                statement="SELECT *, greatest(raw_prediction, CAST(0 AS DOUBLE)) "
                "AS predicted_pickup_count FROM __THIS__"
            ),
        ]
    )


def fit_pipeline(training):
    rows = training.select(
        *INPUT_COLUMNS, F.col("target_pickup_count").cast("double").alias("label")
    )
    model = build_pipeline().fit(rows)
    require(
        list(model.stages[1].categorySizes) == [24, 7],
        "Training rows do not cover all 24 hours and 7 weekdays",
    )
    return model


def predict(model, frame, keys):
    """Keep every input row; unavailable history yields a null prediction."""
    columns = list(dict.fromkeys([*keys, *INPUT_COLUMNS]))
    predicted = model.transform(frame.where(history_ready()).select(*columns)).select(
        *keys, F.col("predicted_pickup_count").alias("model_prediction")
    )
    return frame.select(*keys).join(predicted, keys, "left")


def mae(frame, columns):
    """Exact decimal sums keep the metric independent of Spark's merge order."""
    totals = frame.agg(
        F.count("*").alias("rows"),
        *[
            F.sum(
                F.abs(F.col(column) - F.col("actual_pickup_count")).cast(
                    "decimal(30,12)"
                )
            ).alias(name)
            for name, column in columns.items()
        ],
    ).first()
    return {
        "rows": totals["rows"],
        "mae_pickups_per_zone_hour": {
            name: float(totals[name]) / totals["rows"] if totals["rows"] else None
            for name in columns
        },
    }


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


def verify_pinned(root, batch, expected_sha, list_files):
    folder = root / batch
    marker = folder / "report.json"
    if not marker.is_file():
        raise FileNotFoundError(f"Pinned report missing: {marker}")
    require(sha(marker) == expected_sha, f"Pinned report checksum mismatch: {marker}")
    report = json.loads(marker.read_text(encoding="utf-8"))
    require(
        folder.name == f"batch={zone_hourly.identity_hash(report['identity'])[:24]}"
        and report["inventory"] == list_files(folder),
        f"Pinned batch identity or file inventory mismatch: {folder}",
    )
    return folder, report


def load_baseline(spark, root):
    folder, report = verify_pinned(
        root, BASELINE_BATCH, BASELINE_REPORT_SHA, baseline.output_inventory
    )
    frame = spark.read.parquet(str(folder / "predictions"))
    require(
        frame.schema.jsonValue() == report["schema"]
        and frame.count() == report["eligible_rows"],
        "Saved weekly baseline differs from its report",
    )
    unique_keys(frame, ["zone_id", "target_hour"], "weekly baseline")
    return frame, report


def publish(folder, produce, rebuild, *, verify_only):
    """Stage, mark and verify an immutable batch; an existing one is only verified."""
    marker = folder / "report.json"

    def verified():
        if not marker.is_file():
            raise FileNotFoundError(f"Publication marker missing; inspect {marker}")
        saved = json.loads(marker.read_text(encoding="utf-8"))
        current = rebuild(folder)
        stable = {k: v for k, v in saved.items() if k != "created_utc"}
        require(
            stable == json.loads(json.dumps(current)),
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
                names = produce(stage)
                report = {
                    **rebuild(stage),
                    "created_utc": datetime.now(UTC).isoformat(),
                }
                staged_marker = stage / "report.json.part"
                with staged_marker.open("w", encoding="utf-8") as output:
                    json.dump(report, output, indent=2, allow_nan=False)
                    output.write("\n")
                    output.flush()
                    os.fsync(output.fileno())
                folder.mkdir()
                for part in names:
                    (stage / part).rename(folder / part)
                publish_no_replace(staged_marker, marker)
            return "published", verified()
        finally:
            stream.close()
            lock.unlink()


def model_identity(spark):
    return {
        "input_hourly": (baseline.INPUT_BATCH / "hourly").as_posix(),
        "input_report_sha256": baseline.INPUT_REPORT_SHA,
        "weekly_baseline": (BASELINE_BATCH / "predictions").as_posix(),
        "weekly_baseline_report_sha256": BASELINE_REPORT_SHA,
        "train_window": [value.isoformat() for value in TRAIN],
        "validation_window": [value.isoformat() for value in VALIDATION],
        "input_columns": INPUT_COLUMNS,
        "features": FEATURES,
        "params": PARAMS,
        "code_sha256": sha(__file__),
        "spark_version": pyspark.__version__,
        "numpy_version": numpy.__version__,
        "master": spark.sparkContext.master,
        "shuffle_partitions": SHUFFLE_PARTITIONS,
    }


def model_folder(artifacts, identity):
    return artifacts / MODEL_ROOT / f"batch={zone_hourly.identity_hash(identity)[:24]}"


def train(spark, root, artifacts, *, verify_only=False):
    hourly = baseline.load_input(spark, root)
    weekly, _ = load_baseline(spark, root)
    # Test-week targets are dropped before any fitting or evaluation.
    features = offline_features(hourly).where(
        F.col("target_hour") < _ntz(VALIDATION[1])
    )
    features = features.cache()
    usable = history_ready() & target_ready()
    warmup = features.where(F.col("target_hour") < _ntz(TRAIN[0]))
    train_window = features.where(in_window("target_hour", TRAIN))
    training = train_window.where(usable).orderBy("target_hour", "zone_id")
    training = training.coalesce(1).cache()
    validation = features.where(in_window("target_hour", VALIDATION)).cache()
    row_counts = {
        "warmup_rows_not_used": warmup.count(),
        "train_window_rows": train_window.count(),
        "training_rows": training.count(),
        "validation_window_rows": validation.count(),
    }
    identity = model_identity(spark)
    folder = model_folder(artifacts, identity)
    keys = ["zone_id", "target_hour"]

    def produce(stage):
        fit_pipeline(training).write().save(str(stage / "pipeline"))
        return ["pipeline"]

    def rebuild(location):
        model = PipelineModel.load(str(location / "pipeline"))
        scored = (
            validation.where(target_ready())
            .join(predict(model, validation, keys), keys)
            .join(
                weekly.where("split = 'validation'").select(
                    *keys,
                    F.col("predicted_pickup_count").alias("weekly_prediction"),
                    F.col("actual_pickup_count").alias("baseline_actual"),
                ),
                keys,
                "left",
            )
            .withColumnRenamed("target_pickup_count", "actual_pickup_count")
        )
        require(
            not scored.where("baseline_actual != actual_pickup_count").count(),
            "Saved weekly baseline actuals differ from the hourly targets",
        )
        paired = scored.where(
            "model_prediction IS NOT NULL AND weekly_prediction IS NOT NULL"
        )
        metrics = mae(
            paired,
            {"model": "model_prediction", "weekly_baseline": "weekly_prediction"},
        )
        regression = model.stages[3]
        sizes = model.stages[1].categorySizes
        names = [
            *[f"hour_of_day={i}" for i in range(sizes[0] - 1)],
            *[f"day_of_week={i}" for i in range(sizes[1] - 1)],
            *COUNT_FEATURES,
        ]
        return {
            "report_version": 1,
            "identity": identity,
            "model_relative_path": (folder / "pipeline")
            .relative_to(artifacts)
            .as_posix(),
            "row_counts": row_counts,
            "intercept": regression.intercept,
            "coefficients": dict(
                zip(names, regression.coefficients.toArray().tolist(), strict=True)
            ),
            "validation": {
                **metrics,
                "excluded_rows": row_counts["validation_window_rows"] - metrics["rows"],
            },
            "tracking": "No project MLflow setup; this JSON is the experiment record.",
            "inventory": inventory(location, ["pipeline"]),
        }

    status, report = publish(folder, produce, rebuild, verify_only=verify_only)
    return {"status": status, "report_path": str(folder / "report.json"), **report}


def load_frozen_model(spark, artifacts):
    identity = model_identity(spark)
    folder = model_folder(artifacts, identity)
    marker = folder / "report.json"
    if not marker.is_file():
        raise FileNotFoundError(f"No frozen model for this code and input: {marker}")
    report = json.loads(marker.read_text(encoding="utf-8"))
    require(
        report["identity"] == identity
        and report["inventory"] == inventory(folder, ["pipeline"]),
        f"Frozen model identity or file inventory mismatch: {folder}",
    )
    return PipelineModel.load(str(folder / "pipeline")), marker, report


def load_scoring(spark, root):
    folder, report = verify_pinned(
        root, DELAY_BATCH, DELAY_REPORT_SHA, delay_simulation.output_inventory
    )
    scoring = spark.read.parquet(str(folder / "scoring"))
    require(
        scoring.schema == delay_simulation.SCORING_SCHEMA,
        "Scoring Parquet schema differs from the published contract",
    )
    unique_keys(scoring, ["scenario", "zone_id", "target_hour"], "scoring")
    per_scenario = {
        row.scenario: row["count"]
        for row in scoring.groupBy("scenario").count().collect()
    }
    require(
        per_scenario
        == {name: report["counts"]["scenarios"][name]["rows"] for name in SCENARIOS},
        f"Unexpected scoring rows per scenario: {per_scenario}",
    )
    require(
        not scoring.where(
            ~in_window("target_hour", TEST)
            | (F.col("issue_hour") != F.col("target_hour"))
        ).count(),
        "Scoring rows fall outside the test week or issue hour differs from target",
    )
    keys = [
        scoring.where(F.col("scenario") == name).select("zone_id", "target_hour")
        for name in SCENARIOS
    ]
    require(
        all(same_rows(keys[0], other) for other in keys[1:]),
        "Scenario slices do not share the same keys",
    )
    return folder, scoring.cache(), per_scenario


def check_parity(model, hourly, scoring):
    """Offline history on the test keys must equal the complete scoring slice."""
    keys = ["zone_id", "issue_hour", "target_hour"]
    columns = [*keys, *HISTORY_COLUMNS]
    offline = offline_features(hourly).where(in_window("target_hour", TEST))
    offline = offline.select(*columns).cache()
    complete = scoring.where("scenario = 'complete'")
    published = complete.select(*columns)
    require(
        offline.count() == published.count() and same_rows(offline, published),
        "Offline features differ from the complete scoring slice",
    )
    require(
        not complete.where("simulated_incomplete_history").count(),
        "The complete slice carries a simulated delay flag",
    )
    require(
        same_rows(predict(model, offline, keys), predict(model, published, keys)),
        "Offline and complete-slice predictions differ",
    )
    rows = offline.count()
    offline.unpersist()
    return {
        "test_keys": rows,
        "compared_columns": columns,
        "mismatched_rows": 0,
        "predictions_identical": True,
    }


def predict_scenarios(model, scoring):
    """Predict each slice without its scenario name or flag, then reattach them."""
    keys = ["zone_id", "issue_hour", "target_hour"]
    parts = []
    for name in SCENARIOS:
        part = scoring.where(F.col("scenario") == name)
        routing = part.select(
            *keys,
            "observed_previous_hour_pickup_count",
            "simulated_incomplete_history",
        )
        parts.append(
            predict(model, part.select(*keys, *HISTORY_COLUMNS), keys)
            .join(routing, keys)
            .select(F.lit(name).alias("scenario"), "*")
        )
    return reduce(lambda left, right: left.unionByName(right), parts)


def compare(predictions, labels, weekly):
    """One row per zone-hour with every compared policy and its eligibility."""
    key = ["zone_id", "target_hour"]
    unique_keys(predictions, ["scenario", *key], "saved predictions")
    unique_keys(labels, ["scenario", *key], "scenario labels")
    label_columns = ["target_pickup_count", "target_coverage_status"]
    per_key = labels.select(*key, *label_columns).distinct()
    unique_keys(per_key, key, "scenario labels that differ between scenarios")
    wide = per_key
    for name in SCENARIOS:
        part = predictions.where(F.col("scenario") == name).select(
            *key,
            F.col("model_prediction").alias(f"{name}_prediction"),
            F.col("observed_previous_hour_pickup_count").alias(
                f"{name}_previous_count"
            ),
            F.col("simulated_incomplete_history").alias(f"{name}_flag"),
            F.lit(True).alias(f"{name}_found"),
        )
        wide = wide.join(part, key, "full")
    wide = wide.join(
        weekly.select(
            *key,
            F.col("predicted_pickup_count").alias("weekly_prediction"),
            F.col("actual_pickup_count").alias("baseline_actual"),
        ),
        key,
        "left",
    )
    missing = reduce(
        lambda left, right: left | right,
        [F.col(f"{name}_found").isNull() for name in SCENARIOS],
    )
    require(
        not wide.where(missing | F.col("target_coverage_status").isNull()).count(),
        "Predictions and labels do not cover the same keys",
    )
    require(
        not wide.where("baseline_actual != target_pickup_count").count(),
        "Saved weekly baseline actuals differ from the scenario labels",
    )
    for name in TREATMENTS:
        wide = wide.withColumn(
            f"{name}_fallback_prediction",
            F.when(
                F.col(f"{name}_flag"), F.col("weekly_prediction").cast("double")
            ).otherwise(F.col(f"{name}_prediction")),
        )
        # Without a delay the inputs match, so the prediction must match too.
        require(
            not wide.where(
                ~F.col(f"{name}_flag")
                & ~F.col(f"{name}_prediction").eqNullSafe(F.col("complete_prediction"))
            ).count(),
            f"Unflagged {name} predictions differ from complete history",
        )
    no_model = reduce(
        lambda left, right: left | right,
        [F.col(f"{name}_prediction").isNull() for name in SCENARIOS],
    )
    reason = (
        F.when(
            (F.col("target_coverage_status") != "covered")
            | F.col("target_pickup_count").isNull(),
            "target_unavailable",
        )
        .when(F.col("weekly_prediction").isNull(), "weekly_unavailable")
        .when(no_model, "model_history_unavailable")
    )
    return wide.select(
        *key,
        F.col("target_pickup_count").alias("actual_pickup_count"),
        *POLICIES.values(),
        *[f"{name}_previous_count" for name in SCENARIOS],
        "spread_flag",
        "concentrated_flag",
        (F.col("spread_flag") | F.col("concentrated_flag")).alias("affected"),
        reason.alias("exclusion_reason"),
    )


def summarize(comparison):
    eligible = comparison.where("exclusion_reason IS NULL")
    excluded = {
        row.exclusion_reason: row["count"]
        for row in comparison.where("exclusion_reason IS NOT NULL")
        .groupBy("exclusion_reason")
        .count()
        .collect()
    }
    total = comparison.count()

    def block(frame):
        result = mae(frame, POLICIES)
        values = result["mae_pickups_per_zone_hour"]
        if result["rows"]:
            result["mae_differences"] = {
                "minus_weekly_baseline": {
                    name: values[name] - values["weekly_baseline"]
                    for name in POLICIES
                    if name != "weekly_baseline"
                },
                "treatment_minus_complete": {
                    name: values[name] - values["complete"] for name in TREATMENTS
                },
                "fallback_minus_no_fallback": {
                    name: values[f"{name}_with_fallback"] - values[name]
                    for name in TREATMENTS
                },
            }
        return result

    overall = block(eligible)
    affected = block(eligible.where("affected"))
    flags = eligible.agg(
        F.count(F.when(F.col("spread_flag"), 1)).alias("spread"),
        F.count(F.when(F.col("concentrated_flag"), 1)).alias("concentrated"),
        F.count(F.when(F.col("spread_flag") & F.col("concentrated_flag"), 1)).alias(
            "both"
        ),
    ).first()
    return {
        "paired_keys": total,
        "scored_keys": overall["rows"],
        "excluded_keys": total - overall["rows"],
        "excluded_by_reason": {name: excluded.get(name, 0) for name in EXCLUSIONS},
        "affected_keys": affected["rows"],
        "affected_keys_by_flag": flags.asDict(),
        "overall": overall,
        "affected": affected,
        # Diagnostic: each subset is specific to one treatment, so do not pair
        # these numbers across treatments.
        "diagnostic_own_flag": {
            name: block(eligible.where(F.col(f"{name}_flag"))) for name in TREATMENTS
        },
    }


def replay_example(comparison, scoring):
    """Largest withheld previous-hour count under concentrated delay, by inputs."""
    withheld = F.col("complete_previous_count") - F.col("concentrated_previous_count")
    rows = (
        comparison.where("exclusion_reason IS NULL AND concentrated_flag")
        .orderBy(withheld.desc(), "target_hour", "zone_id")
        .limit(1)
        .collect()
    )
    if not rows:
        return None
    row = rows[0]
    history = (
        scoring.where(
            (F.col("scenario") == "complete")
            & (F.col("zone_id") == row.zone_id)
            & (F.col("target_hour") == _ntz(row.target_hour))
        )
        .select(
            "restored_two_hours_ago_pickup_count",
            "weekly_lag_pickup_count",
        )
        .first()
    )
    values = row.asDict()
    values["target_hour"] = row.target_hour.isoformat()
    return {
        "label": "Historical example. The delay and incomplete-history flag are simulated.",
        "selection": "Largest withheld previous-hour count among eligible keys flagged "
        "under concentrated delay; ties by earlier hour, then lower zone ID. "
        "Not representative of typical error.",
        **history.asDict(),
        **values,
    }


def score(spark, root, artifacts, *, verify_only=False):
    model, model_marker, model_report = load_frozen_model(spark, artifacts)
    hourly = baseline.load_input(spark, root)
    weekly, weekly_report = load_baseline(spark, root)
    delay_folder, scoring, per_scenario = load_scoring(spark, root)
    parity = check_parity(model, hourly, scoring)
    identity = {
        "model_report": model_marker.relative_to(artifacts).as_posix(),
        "model_report_sha256": sha(model_marker),
        "delay_batch": DELAY_BATCH.as_posix(),
        "delay_report_sha256": DELAY_REPORT_SHA,
        "weekly_baseline_report_sha256": BASELINE_REPORT_SHA,
        "input_report_sha256": baseline.INPUT_REPORT_SHA,
        "code_sha256": sha(__file__),
    }
    folder = root / SCORE_ROOT / f"batch={zone_hourly.identity_hash(identity)[:24]}"
    test_weekly = weekly.where("split = 'test'")

    def labelled(location):
        # Labels are opened only here, after predictions exist on disk.
        saved = spark.read.parquet(str(location / "predictions"))
        labels = spark.read.parquet(str(delay_folder / "scenarios")).select(
            "scenario",
            "zone_id",
            "target_hour",
            "target_pickup_count",
            "target_coverage_status",
        )
        return compare(saved, labels, test_weekly)

    def produce(stage):
        predict_scenarios(model, scoring).coalesce(1).sortWithinPartitions(
            "scenario", "target_hour", "zone_id"
        ).write.mode("errorifexists").parquet(str(stage / "predictions"))
        labelled(stage).coalesce(1).sortWithinPartitions(
            "target_hour", "zone_id"
        ).write.mode("errorifexists").parquet(str(stage / "comparison"))
        return ["predictions", "comparison"]

    def rebuild(location):
        saved = spark.read.parquet(str(location / "predictions"))
        require(
            same_rows(saved, predict_scenarios(model, scoring)),
            "Saved predictions differ from the frozen pipeline",
        )
        comparison = spark.read.parquet(str(location / "comparison")).cache()
        require(
            same_rows(comparison, labelled(location)),
            "Saved comparison differs from the recomputed join",
        )
        unique_keys(comparison, ["zone_id", "target_hour"], "saved comparison")
        metrics = summarize(comparison)
        require(
            metrics["paired_keys"] == per_scenario["complete"]
            and saved.count() == sum(per_scenario.values()),
            "Paired row counts differ from the scoring slices",
        )
        expected = weekly_report["splits"]["test"]
        if metrics["scored_keys"] == expected["scored_rows"]:
            weekly_mae = metrics["overall"]["mae_pickups_per_zone_hour"][
                "weekly_baseline"
            ]
            require(
                abs(weekly_mae - expected["mae_pickups_per_zone_hour"]) < 1e-9,
                "Weekly MAE on all test keys differs from the baseline report",
            )
        result = {
            "report_version": 1,
            "identity": identity,
            "label": "Delays and the incomplete-history flag are simulated.",
            "model_frozen_utc": model_report["created_utc"],
            "output_relative_paths": {
                name: (folder / name).relative_to(root).as_posix()
                for name in ("predictions", "comparison")
            },
            "scoring_rows": per_scenario,
            "feature_parity": parity,
            **metrics,
            "replay_example": replay_example(comparison, scoring),
            "schemas": {
                "predictions": saved.schema.jsonValue(),
                "comparison": comparison.schema.jsonValue(),
            },
            "inventory": inventory(location, ["predictions", "comparison"]),
        }
        comparison.unpersist()
        return result

    status, report = publish(folder, produce, rebuild, verify_only=verify_only)
    return {"status": status, "report_path": str(folder / "report.json"), **report}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=("train", "score"))
    parser.add_argument("--data-root", type=Path, default=Path("/app/data"))
    parser.add_argument("--artifacts-root", type=Path, default=Path("/app/artifacts"))
    parser.add_argument(
        "--verify-only",
        action="store_true",
        help="Verify an existing batch without writing",
    )
    args = parser.parse_args()
    try:
        spark = create_spark_session(f"january-demand-model-{args.step}")
        try:
            spark.sparkContext.setLogLevel("WARN")
            spark.conf.set("spark.sql.shuffle.partitions", str(SHUFFLE_PARTITIONS))
            step = train if args.step == "train" else score
            result = step(
                spark,
                args.data_root.resolve(),
                args.artifacts_root.resolve(),
                verify_only=args.verify_only,
            )
        finally:
            spark.stop()
        for key in ("inventory", "schemas", "identity", "coefficients"):
            result.pop(key, None)
        if not args.verify_only:
            mlflow_logging.log_training_run(
                result,
                run_name=f"demand_linear_{args.step}",
                model_name="demand-linear-regression",
            )
        print(json.dumps(result, indent=2, allow_nan=False))
    except Exception:
        logging.exception("January demand model %s failed", args.step)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
