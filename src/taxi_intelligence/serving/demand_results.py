"""Load and check the saved January 2024 demand comparison once, with PyArrow only."""

import hashlib
import json
import math
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

PATH_ENV = "TAXI_DEMAND_COMPARISON_PATH"
DEFAULT_COMPARISON = Path(
    "/app/data/demand/model-scores/yellow/year=2024/month=01/v1/"
    "batch=12e73454fb110b990a465052/comparison"
)
# Only a copy of the verified scoring publication is served, wherever it is stored.
REPORT_SHA256 = "4be1dc23289c64e65f8b14bde1181080d64f1014e34bb81bb202846a3f24fcbd"
PREDICTIONS = (
    "complete_prediction",
    "spread_prediction",
    "concentrated_prediction",
    "spread_fallback_prediction",
    "concentrated_fallback_prediction",
)
COUNTS = (
    "actual_pickup_count",
    "weekly_prediction",
    "complete_previous_count",
    "spread_previous_count",
    "concentrated_previous_count",
)
FLAGS = ("spread_flag", "concentrated_flag", "affected")
SCHEMA = pa.schema(
    [
        ("zone_id", pa.int32()),
        ("target_hour", pa.timestamp("us")),  # timezone-free source clock
        ("actual_pickup_count", pa.int64()),
        ("complete_prediction", pa.float64()),
        ("spread_prediction", pa.float64()),
        ("concentrated_prediction", pa.float64()),
        ("weekly_prediction", pa.int64()),
        ("spread_fallback_prediction", pa.float64()),
        ("concentrated_fallback_prediction", pa.float64()),
        ("complete_previous_count", pa.int64()),
        ("spread_previous_count", pa.int64()),
        ("concentrated_previous_count", pa.int64()),
        ("spread_flag", pa.bool_()),
        ("concentrated_flag", pa.bool_()),
        ("affected", pa.bool_()),
        ("exclusion_reason", pa.string()),
    ]
)


class DemandArtifactError(RuntimeError):
    """The demand comparison artifact is missing or not the verified publication."""


@dataclass(frozen=True)
class DemandResults:
    rows: dict[tuple[int, datetime], dict]
    zones: frozenset[int]
    scoring_batch: str


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _file_facts(path):
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return {"bytes": path.stat().st_size, "sha256": digest}


def _index_rows(table):
    rows = {}
    for row in table.to_pylist():
        zone, hour = row["zone_id"], row["target_hour"]
        _require(
            zone is not None
            and zone > 0
            and hour is not None
            and hour == hour.replace(minute=0, second=0, microsecond=0),
            f"Invalid (zone_id, target_hour) key: {(zone, hour)}",
        )
        _require((zone, hour) not in rows, f"Duplicate key: {(zone, hour)}")
        _require(
            row["exclusion_reason"] is None
            and all(row[name] is not None and row[name] >= 0 for name in COUNTS)
            and all(
                row[name] is not None and math.isfinite(row[name]) and row[name] >= 0
                for name in PREDICTIONS
            )
            and all(row[name] is not None for name in FLAGS),
            f"Incomplete or invalid values for {(zone, hour)}",
        )
        rows[zone, hour] = row
    return rows


def load_comparison(path, expected_report_sha256=REPORT_SHA256):
    """Return every saved result keyed by (zone_id, target_hour), or fail clearly."""
    folder = Path(path)
    report_path = folder.parent / "report.json"
    try:
        _require(folder.is_dir(), "comparison directory not found")
        _require(report_path.is_file(), f"sibling report not found: {report_path}")
        contents = report_path.read_bytes()
        _require(
            hashlib.sha256(contents).hexdigest() == expected_report_sha256,
            "sibling report checksum differs from the verified publication",
        )
        report = json.loads(contents)
        _require(report["report_version"] == 1, "unsupported report version")
        prefix = "comparison/"
        listed = {
            name: facts
            for name, facts in report["inventory"].items()
            if name.startswith(prefix)
        }
        found = {
            prefix + file.relative_to(folder).as_posix(): _file_facts(file)
            for file in folder.rglob("*")
            if file.is_file()
        }
        _require(listed == found, "files differ from the report inventory")
        parts = sorted(folder.glob("part-*.parquet"))
        _require(parts, "no Parquet part files")
        tables = [pq.ParquetFile(part).read() for part in parts]
        for table in tables:
            _require(
                table.schema.remove_metadata().equals(SCHEMA),
                f"unexpected physical schema:\n{table.schema}",
            )
        rows = _index_rows(pa.concat_tables(tables))
        _require(
            len(rows) == report["paired_keys"] == report["scored_keys"],
            "row count differs from the report",
        )
        scoring_batch = Path(report["output_relative_paths"]["comparison"]).parent.name
    except (OSError, ValueError, KeyError, TypeError, pa.ArrowException) as error:
        raise DemandArtifactError(
            f"Demand comparison artifact is missing or invalid at {folder}: {error}"
        ) from error
    return DemandResults(rows, frozenset(zone for zone, _ in rows), scoring_batch)
