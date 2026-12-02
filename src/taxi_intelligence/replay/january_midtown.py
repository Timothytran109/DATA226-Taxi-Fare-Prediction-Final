"""Replay and verify one Midtown Center forecast through Kafka and Spark."""

import argparse
import json
import math
import os
import shutil
import tempfile
from datetime import datetime, timedelta
from functools import partial
from pathlib import Path

from pyspark.sql import functions as F
from pyspark.sql.types import TimestampNTZType

from taxi_intelligence.ingestion.acquire import publish_no_replace
from taxi_intelligence.ingestion.inspect import create_spark_session
from taxi_intelligence.processing.batch import sha

TOPIC = "data226-january-midtown-161-v1"
REPLAY_ID = "jan-2024-midtown-161-1900-v1"
BROKER = "kafka:29092"
STATE_ROOT = Path("/app/replay")
DATA_ROOT = Path("/app/data")
ARTIFACTS = Path("/app/artifacts")
ZONE_ID = 161
SCENARIO = "concentrated"
ISSUE = datetime(2024, 1, 25, 19)
HOUR = timedelta(hours=1)
LAGS = (ISSUE - HOUR, ISSUE - 2 * HOUR, ISSUE - 168 * HOUR)
DELAY_BATCH = Path(
    "demand/delay-simulation/yellow/year=2024/month=01/v1/batch=d68438c84a988999363ebfa0"
)
MODEL_BATCH = Path(
    "demand-model/yellow/year=2024/month=01/v1/batch=faf2bdb5258f3dfa4a37418d"
)
SCORE_BATCH = Path(
    "demand/model-scores/yellow/year=2024/month=01/v1/batch=12e73454fb110b990a465052"
)
DELAY_SHA = "1565c825997446b1a95a5f66adf65675666c7fd32e92f02c4ce53809ef62b5b6"
MODEL_SHA = "539b132106604af4f4f9a9839113c254ed5fe7c7d57d1537a2790b160bb151b2"
SCORE_SHA = "4be1dc23289c64e65f8b14bde1181080d64f1014e34bb81bb202846a3f24fcbd"
EVENT_SCHEMA = "event_type string, available_at string, pickup_hour string, pickup_count_delta long"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def make_event(name, event_type, available_at, *, pickup_hour=None, count=None):
    return {
        "schema_version": 1,
        "event_id": f"{REPLAY_ID}:{name}",
        "replay_id": REPLAY_ID,
        "event_type": event_type,
        "zone_id": ZONE_ID,
        "scenario": SCENARIO,
        "simulated_delay": True,
        "available_at": available_at.isoformat(),
        "pickup_hour": pickup_hour.isoformat() if pickup_hour is not None else None,
        "pickup_count_delta": count,
    }


def events_for_case(counts, withheld):
    require(
        all(type(n) is int and n >= 0 for n in counts)
        and type(withheld) is int
        and withheld > 0,
        "Replay needs three covered counts and a positive withheld count",
    )
    delta = partial(make_event, event_type="aggregate_pickup_delta")
    initial = [
        delta(
            "weekly", available_at=LAGS[2] + HOUR, pickup_hour=LAGS[2], count=counts[2]
        ),
        delta("older", available_at=ISSUE, pickup_hour=LAGS[1], count=counts[1]),
        delta("observed", available_at=ISSUE, pickup_hour=LAGS[0], count=counts[0]),
        make_event("issue", "forecast_cutoff", ISSUE),
    ]
    next_hour = ISSUE + HOUR
    restored = [
        delta("withheld", available_at=next_hour, pickup_hour=LAGS[0], count=withheld),
        make_event("restore", "restoration_cutoff", next_hour),
    ]
    return initial, restored


def case_row(frame, columns, *, scenario=None, hour=ISSUE):
    require(
        isinstance(frame.schema["target_hour"].dataType, TimestampNTZType),
        "Pinned artifact target_hour must be timestamp_ntz",
    )
    wanted = (F.col("zone_id") == ZONE_ID) & (
        F.col("target_hour") == F.lit(hour.isoformat()).cast("timestamp_ntz")
    )
    if scenario is not None:
        wanted = wanted & (F.col("scenario") == scenario)
    rows = frame.where(wanted).select(*columns).limit(2).collect()
    require(
        len(rows) == 1,
        f"Expected one pinned artifact row for zone {ZONE_ID}, hour {hour}",
    )
    return rows[0].asDict()


def send_events(spark, events):
    rows = [
        (i, event["event_id"], json.dumps(event, sort_keys=True), 0)
        for i, event in enumerate(events)
    ]
    (
        spark.createDataFrame(
            rows, "sequence int, key string, value string, partition int"
        )
        .coalesce(1)
        .sortWithinPartitions("sequence")
        .select("key", "value", "partition")
        .write.format("kafka")
        .option("kafka.bootstrap.servers", BROKER)
        .option("kafka.enable.idempotence", "true")
        .option("topic", TOPIC)
        .save()
    )


def kafka_reader(reader):
    return (
        reader.format("kafka")
        .option("kafka.bootstrap.servers", BROKER)
        .option("subscribe", TOPIC)
        .option("startingOffsets", "earliest")
        .option("failOnDataLoss", "true")
        .load()
    )


def drain_events(spark, state, expected_new):
    query = (
        kafka_reader(spark.readStream)
        .selectExpr(
            "CAST(key AS STRING) AS event_key",
            "CAST(value AS STRING) AS payload",
            "partition",
            "offset",
        )
        .writeStream.format("parquet")
        .option("checkpointLocation", str(state / "checkpoint"))
        .trigger(availableNow=True)
        .start(str(state / "events"))
    )
    try:
        if not query.awaitTermination(60):
            raise TimeoutError(
                "Kafka replay did not finish its available-now phase in 60 seconds"
            )
    finally:
        if query.isActive:
            query.stop()
    inputs = sum(progress["numInputRows"] for progress in query.recentProgress)
    require(
        inputs == expected_new,
        f"Expected {expected_new} new Kafka records, read {inputs}",
    )
    return str(query.id)


def verify_events(spark, state, expected):
    frame = spark.read.parquet(str(state / "events"))
    rows = frame.orderBy("partition", "offset").limit(len(expected) + 1).collect()
    require(
        len(rows) == len(expected), "Kafka log has missing or duplicate replay events"
    )
    for index, (row, event) in enumerate(zip(rows, expected, strict=True)):
        require(
            (row.partition, row.offset, row.event_key, json.loads(row.payload))
            == (0, index, event["event_id"], event),
            f"Unexpected Kafka event ID, payload or offset at {index}",
        )
    return frame


def decode_events(frame):
    return (
        frame.select(F.from_json("payload", EVENT_SCHEMA).alias("event"))
        .select("event.*")
        .withColumn("available_at", F.col("available_at").cast("timestamp_ntz"))
        .withColumn("pickup_hour", F.col("pickup_hour").cast("timestamp_ntz"))
    )


def assemble(frame, cutoff):
    """Aggregate the target's three lag buckets as of a simulated NTZ cutoff."""
    time = F.lit(cutoff.isoformat()).cast("timestamp_ntz")
    source = F.col("pickup_hour")
    available = (
        decode_events(frame)
        .where(
            (F.col("event_type") == "aggregate_pickup_delta")
            & (F.col("available_at") <= time)
            & (source + F.expr("INTERVAL 1 HOUR") <= time)
        )
        .groupBy("pickup_hour")
        .agg(F.sum("pickup_count_delta").alias("pickups"))
        .limit(len(LAGS) + 1)
        .collect()
    )
    counts = {row.pickup_hour: row.pickups for row in available}
    require(
        set(counts) == set(LAGS),
        "Replay cutoff did not produce the three covered lag buckets",
    )
    return tuple(counts[lag] for lag in LAGS)


def write_json_once(path, row):
    with tempfile.TemporaryDirectory(dir=path.parent) as folder:
        temporary = Path(folder) / "publication.json"
        with temporary.open("w", encoding="utf-8") as file:
            json.dump(row, file, allow_nan=False, sort_keys=True, indent=2)
            file.write("\n")
            file.flush()
            os.fsync(file.fileno())
        publish_no_replace(temporary, path)


def state_path(root=STATE_ROOT):
    path = root / REPLAY_ID
    if root.is_symlink() or path.is_symlink():
        raise ValueError(f"Refusing a symlink for replay state: {path}")
    return path


def reset(root=STATE_ROOT):
    path = state_path(root)
    if path.exists():
        shutil.rmtree(path)
    return path


def score(spark, frozen, history, history_spec, input_columns):
    types = ["target_hour timestamp_ntz"]
    values = [ISSUE]
    for (count_column, coverage_column, _), count in zip(
        history_spec, history, strict=True
    ):
        types.extend([f"{count_column} bigint", f"{coverage_column} string"])
        values.extend([count, "covered"])
    frame = spark.createDataFrame([tuple(values)], ", ".join(types))
    predictions = frozen.transform(frame.select(*input_columns))
    return predictions.select("predicted_pickup_count").first()[0]


def verify_parity(spark, verify_pinned, inventory, delay, scoring, forecast, restored):
    scores, scores_report = verify_pinned(
        DATA_ROOT,
        SCORE_BATCH,
        SCORE_SHA,
        partial(inventory, names=["comparison", "predictions"]),
    )
    comparison = spark.read.parquet(str(scores / "comparison"))
    predictions = spark.read.parquet(str(scores / "predictions"))
    require(
        comparison.schema.jsonValue() == scores_report["schemas"]["comparison"]
        and predictions.schema.jsonValue() == scores_report["schemas"]["predictions"],
        "Pinned scores schema mismatch",
    )
    reference = case_row(
        comparison,
        [
            "concentrated_prediction",
            "concentrated_fallback_prediction",
            "complete_prediction",
            "weekly_prediction",
            "actual_pickup_count",
            "complete_previous_count",
            "concentrated_previous_count",
        ],
    )
    saved_prediction = case_row(predictions, ["model_prediction"], scenario=SCENARIO)[
        "model_prediction"
    ]
    actual = case_row(
        spark.read.parquet(str(delay / "scenarios")),
        ["target_pickup_count", "target_coverage_status"],
        scenario=SCENARIO,
    )
    next_history = case_row(
        scoring,
        ["restored_two_hours_ago_pickup_count", "two_hours_ago_coverage_status"],
        scenario=SCENARIO,
        hour=ISSUE + HOUR,
    )
    require(
        actual["target_coverage_status"] == "covered"
        and actual["target_pickup_count"] == reference["actual_pickup_count"],
        "Evaluation label differs from pinned comparison",
    )
    require(
        next_history["two_hours_ago_coverage_status"] == "covered"
        and restored
        == next_history["restored_two_hours_ago_pickup_count"]
        == reference["complete_previous_count"],
        "Restored count differs from the next pinned issue",
    )
    predicted = forecast["frozen_model_prediction"]
    require(
        math.isclose(
            predicted, reference["concentrated_prediction"], abs_tol=1e-9, rel_tol=0
        )
        and math.isclose(predicted, saved_prediction, abs_tol=1e-9, rel_tol=0)
        and forecast["weekly_fallback_prediction"]
        == reference["weekly_prediction"]
        == reference["concentrated_fallback_prediction"]
        and forecast["observed_previous_hour_pickup_count"]
        == reference["concentrated_previous_count"],
        "Replay prediction or input differs from the full-precision saved comparison",
    )
    mae = scores_report["overall"]["mae_pickups_per_zone_hour"]
    return {
        "historical_actual_pickup_count": actual["target_pickup_count"],
        "reference_concentrated_prediction": reference["concentrated_prediction"],
        "reference_complete_prediction": reference["complete_prediction"],
        "held_out_zone_hours": scores_report["overall"]["rows"],
        "held_out_complete_mae": mae["complete"],
        "held_out_concentrated_mae": mae["concentrated"],
        "absolute_prediction_parity_error": abs(
            predicted - reference["concentrated_prediction"]
        ),
    }


def run():
    from pyspark.ml import PipelineModel

    from taxi_intelligence.models.demand.model import (
        HISTORY,
        HISTORY_COLUMNS,
        INPUT_COLUMNS,
        inventory,
        verify_pinned,
    )

    state = state_path()
    state.mkdir()  # A rerun must reset both this directory and the isolated broker.
    spark = create_spark_session("january-midtown-kafka-replay")
    try:
        spark.sparkContext.setLogLevel("WARN")
        spark.conf.set("spark.sql.shuffle.partitions", "2")
        require(
            kafka_reader(spark.read).limit(1).count() == 0,
            "Demo topic is not empty; reset the replay",
        )
        delay, delay_report = verify_pinned(
            DATA_ROOT,
            DELAY_BATCH,
            DELAY_SHA,
            partial(inventory, names=["scenarios", "scoring"]),
        )
        model, _ = verify_pinned(
            ARTIFACTS, MODEL_BATCH, MODEL_SHA, partial(inventory, names=["pipeline"])
        )
        scoring = spark.read.parquet(str(delay / "scoring"))
        scenario = spark.read.parquet(str(delay / "scenarios"))
        require(
            scoring.schema.jsonValue() == delay_report["schemas"]["scoring"]
            and scenario.schema.jsonValue() == delay_report["schemas"]["scenarios"],
            "Pinned delay Parquet schema mismatch",
        )
        inputs = case_row(
            scoring,
            [*HISTORY_COLUMNS, "simulated_incomplete_history"],
            scenario=SCENARIO,
        )
        delayed = case_row(
            scenario,
            ["delayed_pickup_count", *HISTORY_COLUMNS, "simulated_incomplete_history"],
            scenario=SCENARIO,
        )
        require(
            all(inputs[name] == delayed[name] for name in inputs)
            and all(inputs[coverage] == "covered" for _, coverage, _ in HISTORY)
            and inputs["simulated_incomplete_history"],
            "Scoring inputs and simulated scenario history do not agree",
        )
        initial, late = events_for_case(
            tuple(inputs[count] for count, _, _ in HISTORY),
            delayed["delayed_pickup_count"],
        )
        send_events(spark, initial)
        checkpoint_id = drain_events(spark, state, len(initial))
        cutoff_frame = verify_events(spark, state, initial)
        counts = assemble(cutoff_frame, ISSUE)
        require(
            counts == tuple(inputs[count] for count, _, _ in HISTORY),
            "Cutoff history differs from pinned scoring",
        )
        pipeline = PipelineModel.load(str(model / "pipeline"))
        forecast = {
            "label": "Historical replay — live processing",
            "replay_id": REPLAY_ID,
            "scenario": SCENARIO,
            "zone_id": ZONE_ID,
            "issue_hour": ISSUE.isoformat(),
            "target_hour": ISSUE.isoformat(),
            "simulated_incomplete_history": True,
            **{
                name: count for (name, _, _), count in zip(HISTORY, counts, strict=True)
            },
            "frozen_model_prediction": score(
                spark, pipeline, counts, HISTORY, INPUT_COLUMNS
            ),
            "weekly_fallback_prediction": counts[2],
            "frozen_model_report_sha256": MODEL_SHA,
        }
        issued = state / "forecast.json"
        write_json_once(issued, forecast)
        issued_snapshot = (sha(issued), issued.stat().st_mtime_ns)

        send_events(spark, late)
        require(
            drain_events(spark, state, len(late)) == checkpoint_id,
            "Spark checkpoint was not resumed",
        )
        restored_frame = verify_events(spark, state, initial + late)
        restored = assemble(restored_frame, ISSUE + HOUR)
        withheld = delayed["delayed_pickup_count"]
        require(
            restored == (counts[0] + withheld, *counts[1:])
            and assemble(restored_frame, ISSUE) == counts,
            "Restoration must add only the delayed pickups and preserve cutoff history",
        )
        stored = json.loads(issued.read_text(encoding="utf-8"))
        require(
            list(state.glob("forecast*.json")) == [issued]
            and stored == forecast
            and (sha(issued), issued.stat().st_mtime_ns) == issued_snapshot,
            "Issued forecast changed during restoration",
        )
        result = {
            "topic": TOPIC,
            "kafka_offsets": list(range(len(initial + late))),
            "first_phase_records": len(initial),
            "restoration_phase_records": len(late),
            "forecast_rows": 1,
            "forecast": stored,
            "forecast_sha256": issued_snapshot[0],
            "next_simulated_hour": (ISSUE + HOUR).isoformat(),
            "next_hour_newly_available_pickups": withheld,
            "restored_pickups_for_18_00": restored[0],
            "issued_forecast_unchanged": True,
            "checkpoint_resumed": True,
            "delay_report_sha256": DELAY_SHA,
            "comparison_report_sha256": SCORE_SHA,
            **verify_parity(
                spark, verify_pinned, inventory, delay, scoring, forecast, restored[0]
            ),
        }
        write_json_once(state / "report.json", result)
        return result
    finally:
        spark.stop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("run", "reset"))
    args = parser.parse_args()
    if args.action == "reset":
        print(f"Reset only {reset()}")
    else:
        print(json.dumps(run(), allow_nan=False, indent=2))


if __name__ == "__main__":
    main()
