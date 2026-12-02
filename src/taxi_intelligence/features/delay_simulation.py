"""Publish the January 2024 batch pilot for simulated pickup arrival delays."""

import argparse
import hashlib
import json
import logging
import os
import platform
import random
import tempfile
from bisect import bisect_right
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from itertools import accumulate
from pathlib import Path
from typing import NamedTuple

import pyspark
from pyspark.sql import types as T

from taxi_intelligence.features import zone_hourly
from taxi_intelligence.ingestion.acquire import publish_no_replace
from taxi_intelligence.ingestion.inspect import create_spark_session
from taxi_intelligence.processing.batch import sha

INPUT_BATCH = zone_hourly.OUTPUT_ROOT / "batch=9bc0ed5ba9b5a4ef22f127ad"
INPUT_REPORT_SHA = "b11e974a97eeb3860b97b88ba699d0b6d89a85f049e865f4a3edb76f46273f00"
OUTPUT_ROOT = Path("demand/delay-simulation/yellow/year=2024/month=01/v1")
TRAIN_START, TRAIN_END = datetime(2024, 1, 1), datetime(2024, 1, 22)
ISSUE_START, ISSUE_END = datetime(2024, 1, 25), datetime(2024, 2, 1)
HOUR, WEEK = zone_hourly.HOUR, timedelta(days=7)
SEED, CONCENTRATED_ZONE_COUNT, REQUEST_DIVISOR = 226, 10, 10
SCENARIOS = ("complete", "spread", "concentrated")


class ScenarioRow(NamedTuple):
    scenario: str
    zone_id: int
    issue_hour: datetime
    target_hour: datetime
    target_pickup_count: int | None
    target_coverage_status: str
    observed_previous_hour_pickup_count: int | None
    previous_hour_coverage_status: str
    delayed_pickup_count: int
    simulated_incomplete_history: bool
    restored_two_hours_ago_pickup_count: int | None
    two_hours_ago_coverage_status: str
    weekly_lag_pickup_count: int | None
    weekly_lag_coverage_status: str


SCHEMA = T.StructType(
    [
        T.StructField(name, dtype, True, {"role": role})
        for name, dtype, role in [
            ("scenario", T.StringType(), "identifier"),
            ("zone_id", T.IntegerType(), "identifier"),
            ("issue_hour", T.TimestampNTZType(), "identifier"),
            ("target_hour", T.TimestampNTZType(), "identifier"),
            ("target_pickup_count", T.LongType(), "evaluation_only"),
            ("target_coverage_status", T.StringType(), "evaluation_only"),
            ("observed_previous_hour_pickup_count", T.LongType(), "candidate_input"),
            ("previous_hour_coverage_status", T.StringType(), "routing"),
            ("delayed_pickup_count", T.LongType(), "simulation_diagnostic"),
            ("simulated_incomplete_history", T.BooleanType(), "simulation_routing"),
            ("restored_two_hours_ago_pickup_count", T.LongType(), "candidate_input"),
            ("two_hours_ago_coverage_status", T.StringType(), "routing"),
            ("weekly_lag_pickup_count", T.LongType(), "candidate_input"),
            ("weekly_lag_coverage_status", T.StringType(), "routing"),
        ]
    ]
)
SCORING_SCHEMA = T.StructType(
    [
        field
        for field in SCHEMA
        if field.metadata["role"] not in {"evaluation_only", "simulation_diagnostic"}
    ]
)
assert SCHEMA.fieldNames() == list(ScenarioRow._fields)
AUDIT_COLUMNS = [
    "issue_hour",
    "covered_previous_pickups",
    "selected_zone_capacity",
    "requested_each",
    "withheld_each",
    "shortfall_each",
    "spread_affected_zones",
    "concentrated_affected_zones",
]


@dataclass(frozen=True)
class IssuePlan:
    issue_hour: datetime
    covered_previous_pickups: int
    selected_zone_capacity: int
    requested: int
    budget: int
    spread: dict[int, int]
    concentrated: dict[int, int]


def hours(start, end):
    return tuple(start + i * HOUR for i in range((end - start) // HOUR))


def coverage(count):
    return "missing" if count is None else "covered"


def verify_input_files(root):
    folder = root / INPUT_BATCH
    marker = folder / "report.json"
    if not marker.is_file() or not (folder / "hourly").is_dir():
        raise FileNotFoundError(
            f"Pinned hourly report or Parquet directory missing in {folder}"
        )
    contents = marker.read_bytes()
    if hashlib.sha256(contents).hexdigest() != INPUT_REPORT_SHA:
        raise ValueError(f"Pinned hourly report checksum mismatch: {marker}")
    report = json.loads(contents)
    if (
        report["report_version"] != 1
        or report["output_relative_path"] != (INPUT_BATCH / "hourly").as_posix()
        or folder.name != f"batch={zone_hourly.identity_hash(report['identity'])[:24]}"
        or report["inventory"] != zone_hourly.output_inventory(folder)
    ):
        raise ValueError(
            f"Pinned hourly report identity or file inventory mismatch: {folder}"
        )
    return report


def load_hourly(spark, root, report):
    path = root / INPUT_BATCH / "hourly"
    frame = spark.read.option("mergeSchema", "true").parquet(str(path))
    if (
        frame.schema.jsonValue() != report["schema"]
        or [(f.name, f.dataType.simpleString()) for f in frame.schema]
        != zone_hourly.SCHEMA
    ):
        raise ValueError(
            f"Physical hourly schema does not match the pinned report: {path}"
        )

    cells = {}
    zones = set()
    source_hours = set(hours(zone_hourly.START, zone_hourly.END))
    stats = Counter()
    counts = report["counts"]
    for r in frame.limit(counts["zone_hours"] + 1).toLocalIterator():
        key = r.pickup_hour, r.zone_id
        count = r.pickup_count
        if (
            r.zone_id is None
            or r.zone_id <= 0
            or r.pickup_hour not in source_hours
            or r.coverage_status != coverage(count)
            or (count is not None and count < 0)
            or key in cells
        ):
            raise ValueError(
                f"Unexpected hourly key or coverage/count semantics: {key}"
            )
        zones.add(r.zone_id)
        cells[key] = count
        stats[f"{r.coverage_status}_zone_hours"] += 1
        if count is not None:
            stats["zero_zone_hours" if count == 0 else "positive_zone_hours"] += 1
            stats["pickup_count_sum"] += count
    if (
        len(zones) != counts["zones"]
        or len(source_hours) != counts["hours"]
        or len(cells) != len(zones) * len(source_hours)
        or len(cells) != counts["zone_hours"]
        or len(cells) != counts["unique_keys"]
        or any(
            stats[key] != counts[key]
            for key in (
                "covered_zone_hours",
                "missing_zone_hours",
                "zero_zone_hours",
                "positive_zone_hours",
                "pickup_count_sum",
            )
        )
        or stats["pickup_count_sum"] != counts["accepted_trips"]
    ):
        raise ValueError(
            f"Hourly grid or counts do not reconcile to the report: {path}"
        )
    return cells, tuple(sorted(zones))


def select_training_zones(cells, zones, limit=CONCENTRATED_ZONE_COUNT):
    """Freeze rank using only covered counts in the training/history interval."""
    training_hours = hours(TRAIN_START, TRAIN_END)
    ranked = sorted(
        (
            (zone, sum(cells[hour, zone] or 0 for hour in training_hours))
            for zone in zones
        ),
        key=lambda entry: (-entry[1], entry[0]),
    )
    if len(ranked) < limit:
        raise ValueError("Training grid has fewer geographic zones than requested")
    return tuple(ranked[:limit])


def allocate(capacities, budget, *, seed, issue_hour, scenario):
    """Sample distinct ordinal slots in the concatenated zone count ranges."""
    zones = sorted(z for z, capacity in capacities.items() if capacity > 0)
    ends = list(accumulate(capacities[z] for z in zones))
    capacity = ends[-1] if ends else 0
    salt = f"{seed}|{issue_hour.isoformat()}|{scenario}".encode()
    rng = random.Random(int.from_bytes(hashlib.sha256(salt).digest(), "big"))
    return dict(
        Counter(
            zones[bisect_right(ends, slot)]
            for slot in rng.sample(range(capacity), budget)
        )
    )


def plan_delays(cells, zones, selected, issue_hours, *, seed=SEED):
    plans = []
    for hour in issue_hours:
        spread_capacity = {
            zone: count
            for zone in zones
            if (count := cells[hour - HOUR, zone]) is not None
        }
        concentrated_capacity = {
            zone: spread_capacity[zone] for zone in selected if zone in spread_capacity
        }
        spread_total = sum(spread_capacity.values())
        concentrated_total = sum(concentrated_capacity.values())
        requested = spread_total // REQUEST_DIVISOR
        budget = min(requested, spread_total, concentrated_total)
        plans.append(
            IssuePlan(
                hour,
                spread_total,
                concentrated_total,
                requested,
                budget,
                allocate(
                    spread_capacity,
                    budget,
                    seed=seed,
                    issue_hour=hour,
                    scenario="spread",
                ),
                allocate(
                    concentrated_capacity,
                    budget,
                    seed=seed,
                    issue_hour=hour,
                    scenario="concentrated",
                ),
            )
        )
    return plans


def build_rows(cells, zones, plans):
    for plan in plans:
        hour = plan.issue_hour
        for scenario, delays in zip(
            SCENARIOS, ({}, plan.spread, plan.concentrated), strict=True
        ):
            for zone in zones:
                previous = cells[hour - HOUR, zone]
                target = cells[hour, zone]
                restored = cells[hour - 2 * HOUR, zone]
                weekly = cells[hour - WEEK, zone]
                withheld = delays.get(zone, 0)
                yield ScenarioRow(
                    scenario,
                    zone,
                    hour,
                    hour,
                    target,
                    coverage(target),
                    previous - withheld if previous is not None else None,
                    coverage(previous),
                    withheld,
                    withheld > 0,
                    restored,
                    coverage(restored),
                    weekly,
                    coverage(weekly),
                )


def verify_rows(rows, cells, zones, plans, selected):
    """Check the readback grid, original history, and actual per-issue delays."""
    saved = {}
    for row in rows:
        r = ScenarioRow(*row)
        key = r.scenario, r.zone_id, r.issue_hour
        if key in saved:
            raise ValueError(f"Duplicate scenario key: {key}")
        saved[key] = r
    expected_rows = len(SCENARIOS) * len(zones) * len(plans)
    if len(saved) != expected_rows:
        raise ValueError("Scenario row count differs from the expected grid")

    summary = {
        s: {"rows": 0, "delayed_pickups": 0, "affected_zone_hours": 0}
        for s in SCENARIOS
    }
    distinct_affected = {s: set() for s in SCENARIOS}
    audit, restoration_transitions = [], 0
    for plan in plans:
        hour = plan.issue_hour
        per_hour_affected = {}
        for scenario, allocations in zip(
            SCENARIOS, ({}, plan.spread, plan.concentrated), strict=True
        ):
            realized = Counter()
            for zone in zones:
                r = saved.get((scenario, zone, hour))
                if r is None or r.target_hour != hour:
                    raise ValueError(
                        f"Scenario keys or target hour mismatch: {(scenario, zone, hour)}"
                    )
                previous = cells[hour - HOUR, zone]
                target = cells[hour, zone]
                weekly = cells[hour - WEEK, zone]
                restored = cells[hour - 2 * HOUR, zone]
                earlier = saved.get((scenario, zone, hour - HOUR))
                if earlier is not None:
                    earlier_observed = earlier.observed_previous_hour_pickup_count
                    next_restored = (
                        earlier_observed + earlier.delayed_pickup_count
                        if earlier_observed is not None
                        else None
                    )
                    if r.restored_two_hours_ago_pickup_count != next_restored:
                        raise ValueError(
                            f"Next-hour restoration mismatch: {(scenario, zone, hour)}"
                        )
                    restoration_transitions += 1
                if (
                    r.target_pickup_count != target
                    or r.target_coverage_status != coverage(target)
                    or r.weekly_lag_pickup_count != weekly
                    or r.weekly_lag_coverage_status != coverage(weekly)
                    or r.restored_two_hours_ago_pickup_count != restored
                    or r.two_hours_ago_coverage_status != coverage(restored)
                    or r.previous_hour_coverage_status != coverage(previous)
                ):
                    raise ValueError(
                        f"Source target, history or coverage changed: {(scenario, zone, hour)}"
                    )
                delayed = r.delayed_pickup_count
                observed = r.observed_previous_hour_pickup_count
                if (
                    delayed is None
                    or not 0 <= delayed <= (previous or 0)
                    or delayed != allocations.get(zone, 0)
                    or observed
                    != (previous - delayed if previous is not None else None)
                    or r.simulated_incomplete_history is not (delayed > 0)
                    or (scenario == "concentrated" and delayed and zone not in selected)
                ):
                    raise ValueError(
                        f"Delay allocation or observed history mismatch: {(scenario, zone, hour)}"
                    )
                summary[scenario]["rows"] += 1
                if delayed:
                    realized[zone] = delayed
                    distinct_affected[scenario].add(zone)
            withheld = sum(realized.values())
            if withheld != (0 if scenario == "complete" else plan.budget):
                raise ValueError(f"Per-issue delay budget mismatch: {(scenario, hour)}")
            summary[scenario]["delayed_pickups"] += withheld
            summary[scenario]["affected_zone_hours"] += len(realized)
            per_hour_affected[scenario] = len(realized)
        audit.append(
            [
                hour.isoformat(),
                plan.covered_previous_pickups,
                plan.selected_zone_capacity,
                plan.requested,
                plan.budget,
                plan.requested - plan.budget,
                per_hour_affected["spread"],
                per_hour_affected["concentrated"],
            ]
        )

    for scenario in SCENARIOS:
        summary[scenario]["distinct_affected_zones"] = len(distinct_affected[scenario])
    return {
        "rows": len(saved),
        "zones": len(zones),
        "issue_hours": len(plans),
        "requested_per_treatment": sum(p.requested for p in plans),
        "shortfall_per_treatment": sum(p.requested - p.budget for p in plans),
        "issue_hours_with_shortfall": sum(p.requested != p.budget for p in plans),
        "restoration_transitions_checked": restoration_transitions,
        "scenarios": summary,
    }, audit


def output_inventory(folder):
    return {
        file.relative_to(folder).as_posix(): {
            "bytes": file.stat().st_size,
            "sha256": sha(file),
        }
        for name in ("scenarios", "scoring")
        for file in sorted((folder / name).rglob("*"))
        if file.is_file()
    }


def verify_outputs(spark, folder, cells, zones, plans, selected):
    scenarios = spark.read.parquet(str(folder / "scenarios"))
    scoring = spark.read.parquet(str(folder / "scoring"))
    if scenarios.schema != SCHEMA or scoring.schema != SCORING_SCHEMA:
        raise ValueError("Scenario or scoring Parquet schema/metadata mismatch")
    expected_rows = len(SCENARIOS) * len(zones) * len(plans)
    counts, audit = verify_rows(
        scenarios.limit(expected_rows + 1).toLocalIterator(),
        cells,
        zones,
        plans,
        selected,
    )
    if (
        scoring.count() != counts["rows"]
        or scoring.exceptAll(scenarios.select(*SCORING_SCHEMA.fieldNames()))
        .limit(1)
        .count()
    ):
        raise ValueError("Scoring Parquet differs from the scenario scoring projection")
    return {
        "counts": counts,
        "hourly_audit_columns": AUDIT_COLUMNS,
        "hourly_audit": audit,
        "schemas": {
            "scenarios": scenarios.schema.jsonValue(),
            "scoring": scoring.schema.jsonValue(),
        },
    }


def publish(folder, make_frame, verify):
    folder.parent.mkdir(parents=True, exist_ok=True)
    lock = folder.with_suffix(".lock")
    with lock.open("x") as stream:
        try:
            stream.write(f"PID {os.getpid()} at {datetime.now(UTC).isoformat()}\n")
            stream.flush()
            if folder.exists():
                return "reused"
            with tempfile.TemporaryDirectory(
                prefix=".stage-", dir=folder.parent
            ) as temp:
                stage = Path(temp)
                frame = make_frame()
                frame.write.mode("errorifexists").parquet(str(stage / "scenarios"))
                frame.select(*SCORING_SCHEMA.fieldNames()).write.mode(
                    "errorifexists"
                ).parquet(str(stage / "scoring"))
                report = verify(stage)
                staged_marker = stage / "report.json.part"
                with staged_marker.open("w", encoding="utf-8") as out:
                    json.dump(report, out, separators=(",", ":"), allow_nan=False)
                    out.write("\n")
                    out.flush()
                    os.fsync(out.fileno())
                folder.mkdir()
                for name in ("scenarios", "scoring"):
                    (stage / name).rename(folder / name)
                publish_no_replace(staged_marker, folder / "report.json")
            return "published"
        finally:
            stream.close()
            lock.unlink()


def process(data_root, *, verify_only=False):
    root = Path(data_root).resolve()
    source = verify_input_files(root)
    spark = create_spark_session("january-demand-delay-simulation")
    try:
        spark.sparkContext.setLogLevel("WARN")
        spark.conf.set("spark.sql.shuffle.partitions", "8")
        cells, zones = load_hourly(spark, root, source)
        ranking = select_training_zones(cells, zones)
        selected = frozenset(zone for zone, _ in ranking)
        plans = plan_delays(cells, zones, selected, hours(ISSUE_START, ISSUE_END))
        identity = {
            "hourly_input": (INPUT_BATCH / "hourly").as_posix(),
            "hourly_input_report": (INPUT_BATCH / "report.json").as_posix(),
            "hourly_input_report_sha256": INPUT_REPORT_SHA,
            "training_start_inclusive": TRAIN_START.isoformat(),
            "training_end_exclusive": TRAIN_END.isoformat(),
            "issue_start_inclusive": ISSUE_START.isoformat(),
            "issue_end_exclusive": ISSUE_END.isoformat(),
            "selected_zone_ranking": [
                {"zone_id": zone, "covered_training_pickups": count}
                for zone, count in ranking
            ],
            "seed": SEED,
            "allocation": "Uniform sample without replacement of ordinal pickup slots in ascending "
            "zone ID order. Python Random is seeded independently with the SHA-256 "
            "integer of seed|issue_hour ISO|scenario.",
            "budget_rule": "floor(covered previous-hour pickups / 10), capped at both scenario capacities",
            "availability": "Simulated one-issue-hour delay of the immediately previous hour only. "
            "Other covered history is available as published. NTZ clock preserved.",
            "code_sha256": sha(__file__),
            "python_version": platform.python_version(),
            "spark_version": pyspark.__version__,
            "master": spark.sparkContext.master,
            "shuffle_partitions": 8,
        }
        folder = (
            root / OUTPUT_ROOT / f"batch={zone_hourly.identity_hash(identity)[:24]}"
        )
        marker = folder / "report.json"
        manifest = {
            "report_version": 1,
            "identity": identity,
            "output_relative_paths": {
                name: (folder / name).relative_to(root).as_posix()
                for name in ("scenarios", "scoring")
            },
        }

        def verify(location):
            return {
                **manifest,
                **verify_outputs(spark, location, cells, zones, plans, selected),
                "inventory": output_inventory(location),
            }

        def make_frame():
            return spark.createDataFrame(build_rows(cells, zones, plans), SCHEMA)

        status = "verified" if verify_only else publish(folder, make_frame, verify)
        if not marker.is_file():
            raise FileNotFoundError(
                f"Scenario publication marker missing; inspect {marker}"
            )
        saved = json.loads(marker.read_text(encoding="utf-8"))
        if any(saved.get(k) != v for k, v in manifest.items()) or saved[
            "inventory"
        ] != output_inventory(folder):
            raise ValueError(
                f"Scenario report identity or inventory mismatch: {folder}"
            )
        if saved != verify(folder):
            raise ValueError(
                f"Scenario report disagrees with Parquet readback: {folder}"
            )
        verify_input_files(root)
        return {
            "status": status,
            "report_path": str(marker),
            "output_relative_paths": saved["output_relative_paths"],
            "counts": saved["counts"],
            "selected_zone_ranking": identity["selected_zone_ranking"],
        }
    finally:
        spark.stop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", default="/app/data")
    parser.add_argument(
        "--verify-only", action="store_true", help="Verify an existing scenario batch"
    )
    args = parser.parse_args()
    try:
        print(
            json.dumps(
                process(args.data_root, verify_only=args.verify_only),
                indent=2,
                allow_nan=False,
            )
        )
    except Exception:
        logging.exception("January demand delay simulation failed")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
