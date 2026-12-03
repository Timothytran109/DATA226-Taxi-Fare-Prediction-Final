"""Fit and evaluate a held-out January–February weekly-demand correction."""

import argparse
import json
from datetime import datetime
from functools import partial
from pathlib import Path

from pyspark.ml import Pipeline, PipelineModel
from pyspark.ml.feature import SQLTransformer, VectorAssembler
from pyspark.ml.regression import GBTRegressor
from pyspark.sql import functions as F

from taxi_intelligence.features import delay_simulation as delays
from taxi_intelligence.features import zone_hourly as hourly
from taxi_intelligence.features.demand import february_hourly as february
from taxi_intelligence.ingestion.inspect import create_spark_session
from taxi_intelligence.models.demand import model as shared
from taxi_intelligence.processing.batch import sha
from taxi_intelligence.experiments import mlflow_logging

TRAIN = (hourly.START, datetime(2024, 2, 15))
VALIDATION = (TRAIN[1], datetime(2024, 2, 22))
TEST = (VALIDATION[1], february.END)
WARMUP = (TRAIN[0], datetime(2024, 1, 8))
DEPTHS = (4, 6)
FIXED_SETTINGS = {
    "maxIter": 24,
    "stepSize": 0.1,
    "minInstancesPerNode": 30,
    "maxBins": 32,
    "seed": 226,
}
COUNTS = shared.COUNT_FEATURES
FEATURES = [*COUNTS, "hour_of_day", "day_of_week", "zone_activity"]
KEY = ["zone_id", "target_hour"]
DATA = Path("/app/data")
ARTIFACTS = Path("/app/artifacts")
SCORE_ROOT = Path("demand/gbt-scores/yellow/year=2024/month=02/v1")
MODEL_ROOT = Path("demand-gbt/yellow/year=2024/month=02/v1")


def load_inputs(spark, feb_report_path):
    jan, jan_report = shared.verify_pinned(
        DATA, delays.INPUT_BATCH, delays.INPUT_REPORT_SHA, hourly.output_inventory
    )
    marker = feb_report_path.resolve()
    directory = marker.parent.relative_to(DATA)
    shared.require(
        marker.name == "report.json" and directory.parent == february.OUTPUT_ROOT,
        "Expected an exact February hourly report",
    )
    feb_sha = sha(marker)
    feb, feb_report = shared.verify_pinned(
        DATA, directory, feb_sha, hourly.output_inventory
    )
    shared.require(
        feb_report["identity"]["accepted_report_sha256"] == february.ACCEPTED_SHA
        and jan_report["identity"]["zone_reference"]
        == feb_report["identity"]["zone_reference"],
        "February lineage or geographic reference differs",
    )
    first, second = [spark.read.parquet(str(p / "hourly")) for p in (jan, feb)]
    shared.require(
        first.schema.jsonValue()
        == jan_report["schema"]
        == feb_report["schema"]
        == second.schema.jsonValue(),
        "Hourly input schemas differ",
    )
    for frame, report in [(first, jan_report), (second, feb_report)]:
        counts = frame.agg(F.count("*"), F.sum("pickup_count")).first()
        shared.require(
            counts[0] == report["counts"]["zone_hours"]
            and counts[1] == report["counts"]["pickup_count_sum"],
            "Verified hourly grid count or pickup sum differs",
        )
    return (
        first,
        first.unionByName(second).cache(),
        {
            "january_report_sha256": delays.INPUT_REPORT_SHA,
            "february_report_sha256": feb_sha,
            "february_report": marker.relative_to(DATA).as_posix(),
        },
    )


def check_boundary(january, features):
    details = {}
    for count, status, offset in shared.HISTORY:
        end = february.START + offset * hourly.HOUR
        feb_rows = features.where(
            shared.in_window("target_hour", (february.START, end))
        )
        expected = january.where(
            shared.in_window(
                "pickup_hour", (february.START - offset * hourly.HOUR, february.START)
            )
        ).select(
            "zone_id",
            (F.col("pickup_hour") + F.expr(f"INTERVAL {offset} HOURS")).alias(
                "target_hour"
            ),
            F.col("pickup_count").alias(count),
            F.col("coverage_status").alias(status),
        )
        shared.require(
            shared.same_rows(expected, feb_rows.select(*KEY, count, status)),
            f"Exact January-to-February {offset}-hour lag join differs",
        )
        details[str(offset)] = expected.count()
    return details


def prep_pipeline(depth, activity):
    case_sql = " ".join(f"WHEN {zone} THEN {value:.17g}" for zone, value in activity)
    counts = ", ".join(
        f"CAST({source} AS DOUBLE) AS {name}"
        for name, (source, _, _) in zip(COUNTS, shared.HISTORY, strict=True)
    )
    return Pipeline(
        stages=[
            SQLTransformer(
                statement=f"SELECT *, {counts}, hour(target_hour) AS hour_of_day, "
                f"weekday(target_hour) AS day_of_week, "
                f"CAST(CASE zone_id {case_sql} END AS DOUBLE) AS zone_activity FROM __THIS__"
            ),
            VectorAssembler(
                inputCols=FEATURES, outputCol="features", handleInvalid="error"
            ),
            GBTRegressor(
                maxDepth=depth,
                featuresCol="features",
                labelCol="residual",
                predictionCol="residual_prediction",
                **FIXED_SETTINGS,
            ),
            SQLTransformer(
                statement="SELECT *, greatest(0D, weekly_lag_count + residual_prediction) "
                "AS predicted_pickup_count FROM __THIS__"
            ),
        ]
    )


def validation_metrics(pipeline, frame):
    labels = frame.select(
        *KEY,
        F.col("target_pickup_count").alias("actual_pickup_count"),
        F.col("weekly_lag_pickup_count").alias("weekly_prediction"),
    )
    predictions = shared.predict(pipeline, frame, KEY)
    return shared.mae(
        labels.join(predictions, KEY),
        {"gbt": "model_prediction", "weekly": "weekly_prediction"},
    )


def freeze(spark, features, activity, input_identity):
    train = features.where(shared.in_window("target_hour", TRAIN))
    train_ready = train.where(shared.history_ready() & shared.target_ready())
    fitting = train_ready.select(
        *KEY,
        *shared.HISTORY_COLUMNS,
        (F.col("target_pickup_count") - F.col("weekly_lag_pickup_count"))
        .cast("double")
        .alias("residual"),
    ).cache()
    val = features.where(shared.in_window("target_hour", VALIDATION))
    ready = val.where(shared.history_ready() & shared.target_ready()).cache()
    counts = {
        "train_window_keys": train.count(),
        "train_fitting_keys": fitting.count(),
        "validation_window_keys": val.count(),
        "validation_scored_keys": ready.count(),
    }
    identity = {
        **input_identity,
        "code_sha256": sha(__file__),
        "spark": spark.version,
        "train": [d.isoformat() for d in TRAIN],
        "warmup": [d.isoformat() for d in WARMUP],
        "validation": [d.isoformat() for d in VALIDATION],
        "calendar": "numeric NTZ hour and weekday, Monday=0",
        "activity": "log1p(mean covered pickups by zone over Jan 1–7)",
        "zone_activity": dict(activity),
        "features": FEATURES,
        "candidate_depths": DEPTHS,
        "fixed_parameters": FIXED_SETTINGS,
        "label": "target count minus weekly lag",
        "forecast": "max(0, weekly lag + predicted residual)",
    }
    folder = ARTIFACTS / MODEL_ROOT / f"batch={hourly.identity_hash(identity)[:24]}"

    def best(results):
        return min(
            results,
            key=lambda r: (
                r["metrics"]["mae_pickups_per_zone_hour"]["gbt"],
                r["depth"],
            ),
        )

    def produce(stage):
        candidates = []
        winner = None
        for depth in DEPTHS:
            pipeline = prep_pipeline(depth, activity).fit(fitting)
            metrics = validation_metrics(pipeline, ready)
            print(f"Validation depth={depth}: {metrics}", flush=True)
            evidence = {"depth": depth, "metrics": metrics}
            candidates.append(evidence)
            if best(candidates) is evidence:
                winner = pipeline
        winner.write().save(str(stage / "pipeline"))
        (stage / "selection").mkdir()
        (stage / "selection" / "validation.json").write_text(
            json.dumps(candidates), encoding="utf-8"
        )
        return ["pipeline", "selection"]

    def rebuild(location):
        results = json.loads(
            (location / "selection" / "validation.json").read_text(encoding="utf-8")
        )
        winner = best(results)
        pipeline = PipelineModel.load(str(location / "pipeline"))
        shared.require(
            [r["depth"] for r in results] == list(DEPTHS)
            and pipeline.stages[2].getMaxDepth() == winner["depth"]
            and validation_metrics(pipeline, ready) == winner["metrics"],
            "Frozen pipeline and validation selection disagree",
        )
        return {
            "report_version": 1,
            "identity": identity,
            "row_counts": counts,
            "selection": results,
            "winner": winner,
            "inventory": shared.inventory(location, ["pipeline", "selection"]),
        }

    try:
        status, saved = shared.publish(folder, produce, rebuild, verify_only=False)
        print(f"Model {status}: {folder}", flush=True)
        return folder, saved
    finally:
        fitting.unpersist()
        ready.unpersist()


def delay_inputs(spark, source, zone_ids):
    rank = (
        source.where(
            shared.in_window("pickup_hour", TRAIN)
            & (F.col("coverage_status") == "covered")
        )
        .groupBy("zone_id")
        .agg(F.sum("pickup_count").alias("training_pickups"))
        .orderBy(F.desc("training_pickups"), "zone_id")
        .limit(10)
        .collect()
    )
    selected = frozenset(row.zone_id for row in rank)
    shared.require(
        len(selected) == 10, "Concentrated delay requires ten training-ranked zones"
    )
    window = (TEST[0] - 168 * hourly.HOUR, TEST[1])
    scope = source.where(shared.in_window("pickup_hour", window))
    expected = len(zone_ids) * len(delays.hours(*window))
    cells = {
        (r.pickup_hour, r.zone_id): r.pickup_count
        if r.coverage_status == "covered"
        else None
        for r in scope.limit(expected + 1).toLocalIterator()
    }
    shared.require(
        len(cells) == expected, "Test and lag context is missing source keys"
    )
    plan = delays.plan_delays(cells, zone_ids, selected, delays.hours(*TEST))
    scenarios = spark.createDataFrame(
        delays.build_rows(cells, zone_ids, plan), delays.SCHEMA
    )
    verify_delays = partial(
        delays.verify_rows, cells=cells, zones=zone_ids, plans=plan, selected=selected
    )
    return scenarios, verify_delays, [row.asDict() for row in rank]


def evaluate(spark, source, features, zone_ids, frozen, model_report, boundary):
    pipeline = PipelineModel.load(str(frozen / "pipeline"))
    scenarios, check_delays, rank = delay_inputs(spark, source, zone_ids)
    complete = scenarios.where("scenario = 'complete'")
    history = features.where(shared.in_window("target_hour", TEST))
    columns = [
        *KEY,
        *shared.HISTORY_COLUMNS,
        "target_pickup_count",
        "target_coverage_status",
    ]
    shared.require(
        shared.same_rows(complete.select(*columns), history.select(*columns)),
        "Complete delay slice differs from exact timestamp joins",
    )
    labels = scenarios.select(
        "scenario", *KEY, "target_pickup_count", "target_coverage_status"
    )
    scoring = scenarios.select(*delays.SCORING_SCHEMA.fieldNames())
    predictions = shared.predict_scenarios(pipeline, scoring).cache()
    weekly = history.select(
        *KEY,
        F.col("target_pickup_count").alias("actual_pickup_count"),
        F.when(
            F.col("weekly_lag_coverage_status") == "covered",
            F.col("weekly_lag_pickup_count"),
        ).alias("predicted_pickup_count"),
    )
    comparison = shared.compare(predictions, labels, weekly).cache()
    identity = {
        "model_report_sha256": sha(frozen / "report.json"),
        "frozen_model_path": frozen.relative_to(ARTIFACTS).as_posix(),
        "test": [d.isoformat() for d in TEST],
        "training_rank": rank,
        "delay_seed": delays.SEED,
        "delay_requested": "floor(covered previous-hour pickups / 10)",
        "delay_method": "January matched allocation without replacement; restored after one issue hour",
    }
    folder = DATA / SCORE_ROOT / f"batch={hourly.identity_hash(identity)[:24]}"

    def produce(stage):
        scenarios.write.parquet(str(stage / "scenarios"))
        comparison.write.parquet(str(stage / "comparison"))
        return ["scenarios", "comparison"]

    def rebuild(location):
        saved_scenarios = spark.read.parquet(str(location / "scenarios"))
        saved = spark.read.parquet(str(location / "comparison")).cache()
        try:
            shared.require(
                saved_scenarios.schema == delays.SCHEMA
                and saved.schema == comparison.schema,
                "Published scenario or comparison schema differs",
            )
            shared.require(
                shared.same_rows(saved, comparison),
                "Published held-out predictions differ",
            )
            counts, audit = check_delays(saved_scenarios.toLocalIterator())
            metrics = shared.summarize(saved)
            eligible = saved.where("exclusion_reason IS NULL")
            return {
                "report_version": 1,
                "identity": identity,
                "model_validation": model_report["winner"],
                "train_and_validation_counts": model_report["row_counts"],
                "cross_month_join_keys_by_lag_hours": boundary,
                "held_out": metrics,
                "weekly_lag_zero": shared.mae(
                    eligible.where("weekly_prediction = 0"), shared.POLICIES
                ),
                "weekly_lag_positive": shared.mae(
                    eligible.where("weekly_prediction > 0"), shared.POLICIES
                ),
                "delay_counts": counts,
                "hourly_audit_columns": delays.AUDIT_COLUMNS,
                "hourly_audit": audit,
                "inventory": shared.inventory(location, ["scenarios", "comparison"]),
            }
        finally:
            saved.unpersist()

    try:
        status, saved = shared.publish(folder, produce, rebuild, verify_only=False)
        return {
            "status": status,
            "metrics_json": str(folder / "report.json"),
            "model": str(frozen / "pipeline"),
            "held_out": saved["held_out"],
            "zero_weekly": saved["weekly_lag_zero"],
            "delay_counts": saved["delay_counts"],
        }
    finally:
        comparison.unpersist()
        predictions.unpersist()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--february-report", required=True, type=Path)
    args = parser.parse_args()
    spark = create_spark_session("february-demand-gbt")
    try:
        spark.sparkContext.setLogLevel("WARN")
        spark.conf.set("spark.sql.shuffle.partitions", "8")
        january, source, identity = load_inputs(spark, args.february_report)
        features = shared.offline_features(source).cache()
        boundary = check_boundary(january, features)
        print(f"Cross-month exact joins by lag: {boundary}", flush=True)
        activity = [
            (r.zone_id, r.activity)
            for r in source.where(
                shared.in_window("pickup_hour", WARMUP)
                & (F.col("coverage_status") == "covered")
            )
            .groupBy("zone_id")
            .agg(F.log1p(F.avg("pickup_count")).alias("activity"))
            .orderBy("zone_id")
            .collect()
        ]
        zone_ids = [
            r.zone_id
            for r in source.select("zone_id").distinct().orderBy("zone_id").collect()
        ]
        shared.require(
            [zone for zone, _ in activity] == zone_ids,
            "Each zone needs a covered warm-up history for its activity feature",
        )
        frozen, report = freeze(spark, features, activity, identity)
        comparison = evaluate(
            spark, source, features, zone_ids, frozen, report, boundary
        )
        mlflow_logging.log_training_run(
            comparison,
            run_name="february_demand_gbt",
            model_name="demand-gbt",
        )
        print(json.dumps(comparison, indent=2))
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
